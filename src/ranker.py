import os
import re
import json
import gzip
from datetime import datetime

# Blacklist of IT Consulting services firms
CONSULTING_FIRMS = {
    'tcs', 'tata consultancy services', 'infosys', 'wipro', 'accenture', 
    'cognizant', 'capgemini', 'hcl', 'tech mahindra', 'l&t infotech'
}

# Stage 1 Keyword weights for fast pruning (aligned with challenge JD)
KEYWORD_WEIGHTS = {
    'embeddings': 4, 'retrieval': 4, 'vector': 4, 'milvus': 5, 'pinecone': 5,
    'qdrant': 5, 'weaviate': 5, 'faiss': 5, 'chromadb': 4, 'pytorch': 3,
    'ndcg': 6, 'mrr': 6, 'map': 5, 're-ranking': 5, 're-rank': 5,
    'fine-tuning': 4, 'fine-tune': 4, 'lora': 4, 'qlora': 4, 'peft': 4,
    'nlp': 2, 'llm': 2, 'deep learning': 2, 'machine learning': 2,
    'search engine': 4, 'semantic search': 5, 'hybrid search': 5, 'bm25': 5,
    'opensearch': 5, 'elasticsearch': 5, 'recommender': 4, 'recommendation': 4,
    'transformer': 3, 'bert': 3, 'sentence-transformers': 5, 'bge': 5,
    'fastapi': 3, 'learning to rank': 5, 'information retrieval': 5,
    'dense retrieval': 5, 'rag': 3,
}

JD_SKILL_TERMS = (
    'pinecone', 'milvus', 'qdrant', 'weaviate', 'faiss', 'chromadb', 'embeddings',
    'retrieval', 'vector', 'ndcg', 'mrr', 'map', 'bm25', 'opensearch',
    'elasticsearch', 'pytorch', 'fine-tuning', 'lora', 'fastapi',
    'sentence-transformers', 'hybrid search', 'semantic search', 'information retrieval',
)

WRONG_TITLE_KEYWORDS = (
    'marketing manager', 'marketing', 'sales manager', 'sales executive',
    'human resources', 'hr manager', 'recruiter', 'account manager',
    'business development', 'content writer', 'copywriter',
)

RESEARCH_TITLE_KEYWORDS = (
    'research scientist', 'research fellow', 'postdoc', 'phd candidate',
    'doctoral', 'academic researcher',
)

IR_CAREER_KEYWORDS = (
    'recommendation system', 'recommender', 'search engine', 'hybrid search',
    'semantic search', 'dense retrieval', 'vector search', 'ranking system',
    're-ranking', 'information retrieval', 'search and ranking',
)

def is_honeypot(candidate):
    """
    Checks if the candidate profile is a honeypot (trap) based on logical anomalies.
    Returns: (is_honeypot_bool, reason_string)
    """
    profile = candidate.get('profile', {})
    years_of_experience = profile.get('years_of_experience', 0)
    
    # 1. Experience vs Title check (e.g. Principal/Director/Lead with < 3 years experience)
    titles = [profile.get('current_title', '').lower()]
    for job in candidate.get('career_history', []):
        titles.append(job.get('title', '').lower())
        
    for t in titles:
        if years_of_experience < 3.0 and any(w in t for w in ["principal", "director", "lead", "architect"]):
            return True, f"Experience/title mismatch (<3 yrs but title contains key leadership words)"
            
    # 2. Invalid Expected Salary range
    signals = candidate.get('redrob_signals', {})
    salary = signals.get('expected_salary_range_inr_lpa', {})
    min_sal = salary.get('min', 0)
    max_sal = salary.get('max', 0)
    if min_sal < 0 or max_sal < 0 or max_sal < min_sal:
        return True, f"Invalid expected salary range ({min_sal} - {max_sal} LPA)"
        
    # 3. Invalid Notice Period
    notice = signals.get('notice_period_days', 0)
    if notice > 180 or notice < 0:
        return True, f"Invalid notice period days ({notice} days)"
        
    # 4. Impossible skill duration (skill used longer than total career length)
    total_exp_months = years_of_experience * 12
    for s in candidate.get('skills', []):
        duration = s.get('duration_months', 0)
        if duration > total_exp_months + 1.0:
            return True, f"Impossible skill duration: {s['name']} used for {duration} months with only {years_of_experience} years total experience"
            
    # 5. Expert proficiency but 0 years/duration of skill (stuffed skills check)
    keyword_stuffed = 0
    for s in candidate.get('skills', []):
        prof = s.get('proficiency', '').lower()
        duration = s.get('duration_months', 0)
        if prof in ['advanced', 'expert'] and duration == 0:
            keyword_stuffed += 1
    if keyword_stuffed >= 5:
        return True, f"Keyword stuffing: {keyword_stuffed} expert/advanced skills with 0 months duration"
        
    # 6. Time-travel experience (working at a company before it was founded)
    for job in candidate.get('career_history', []):
        company = job.get('company', '')
        # Check if the company name contains a founding year (e.g. "Startup 2024")
        match = re.search(r'\b(19\d{2}|20\d{2})\b', company)
        if match:
            founded_year = int(match.group(1))
            start_date = job.get('start_date')
            if start_date:
                try:
                    start_year = int(start_date.split('-')[0])
                    if start_year < founded_year:
                        return True, f"Worked at {company} in {start_year} before it was founded in {founded_year}"
                except Exception:
                    pass
                    
    # 7. Chronological signup travel (signing up after last active date)
    signup_str = signals.get('signup_date')
    active_str = signals.get('last_active_date')
    if signup_str and active_str:
        try:
            signup_dt = datetime.strptime(signup_str, '%Y-%m-%d')
            active_dt = datetime.strptime(active_str, '%Y-%m-%d')
            if signup_dt > active_dt:
                return True, f"Chronological signup anomaly: signup_date ({signup_str}) is after last_active_date ({active_str})"
        except Exception:
            pass

    # 8. Experience gap check (claimed experience is not backed by career history)
    if years_of_experience > 1.0:
        total_job_months = sum(job.get('duration_months', 0) for job in candidate.get('career_history', []))
        if years_of_experience * 12 - total_job_months > 24.0:
            return True, f"Experience gap anomaly: claimed experience ({years_of_experience} years) exceeds sum of career history durations ({total_job_months / 12:.2f} years)"

    return False, ""

def is_consulting_only(candidate):
    """
    Checks if a candidate has exclusively worked at IT consulting services firms.
    If they have at least one product company or non-consulting firm experience, return False.
    """
    history = candidate.get('career_history', [])
    if not history:
        return False
        
    consulting_count = 0
    for job in history:
        company_lower = job.get('company', '').lower()
        is_consulting = False
        for firm in CONSULTING_FIRMS:
            if firm in company_lower:
                is_consulting = True
                break
        if is_consulting:
            consulting_count += 1
            
    # If all companies in their history are consulting firms, return True (disqualified)
    return consulting_count == len(history)

def _jd_relevant_skills(candidate, max_n=3):
    """Skills from the profile that match JD retrieval/ranking signals."""
    matches = []
    for s in candidate.get('skills', []):
        name = s.get('name', '')
        if not name:
            continue
        lower = name.lower()
        if any(term in lower for term in JD_SKILL_TERMS):
            matches.append((name, s.get('proficiency', ''), s.get('duration_months', 0)))
    matches.sort(key=lambda x: (-x[2], x[0]))
    return matches[:max_n]

def _career_ir_evidence(candidate):
    """Product-firm search/IR achievements mentioned in career history."""
    evidence = []
    for job in candidate.get('career_history', []):
        company = job.get('company', '')
        desc = (job.get('description') or '').lower()
        title = (job.get('title') or '').lower()
        is_consulting = any(firm in company.lower() for firm in CONSULTING_FIRMS)
        if is_consulting:
            continue
        for kw in IR_CAREER_KEYWORDS:
            if kw in desc or kw in title:
                evidence.append(company or title)
                break
        if len(evidence) >= 2:
            break
    return evidence

def _langchain_only_penalty(candidate):
    """Penalize recent LangChain-only profiles without pre-LLM ML/IR depth."""
    langchain_months = 0.0
    vector_ir_months = 0.0
    ml_months = 0.0
    for s in candidate.get('skills', []):
        name = s.get('name', '').lower()
        dur = float(s.get('duration_months', 0) or 0)
        if 'langchain' in name or 'haystack' in name or 'llamaindex' in name:
            langchain_months += dur
        if any(k in name for k in ['pinecone', 'milvus', 'embeddings', 'retrieval', 'vector', 'ndcg', 'bm25', 'opensearch']):
            vector_ir_months += dur
        if any(k in name for k in ['pytorch', 'tensorflow', 'machine learning', 'deep learning', 'fine-tuning', 'scikit-learn']):
            ml_months += dur
    if langchain_months >= 6 and vector_ir_months < 6 and ml_months < 12:
        return 45.0
    return 0.0

def _wrong_title_penalty(candidate):
    title = (candidate.get('profile') or {}).get('current_title', '').lower()
    if not title:
        return 0.0
    if 'engineer' in title or 'developer' in title or 'scientist' in title:
        return 0.0
    if any(w in title for w in WRONG_TITLE_KEYWORDS):
        return 55.0
    return 0.0

def _research_only_penalty(candidate):
    history = candidate.get('career_history', [])
    if not history:
        return 0.0
    research_jobs = 0
    prod_jobs = 0
    prod_signals = ('production', 'deployed', 'shipped', 'real users', 'traffic', 'scale')
    for job in history:
        title = (job.get('title') or '').lower()
        desc = (job.get('description') or '').lower()
        if any(k in title for k in RESEARCH_TITLE_KEYWORDS):
            research_jobs += 1
        if any(k in desc for k in prod_signals):
            prod_jobs += 1
    if research_jobs >= 2 and prod_jobs == 0:
        return 35.0
    return 0.0

def calculate_technical_fit(candidate):
    """
    Computes a technical matching score based on experience and specific skills.
    Focuses on finding 'gems': candidates with real product-firm search/IR achievements,
    founding spirit, and production deployment history.
    """
    score = 0.0
    profile = candidate.get('profile') or {}
    years_exp = profile.get('years_of_experience', 0.0)
    
    # 1. Experience range scoring (target 5-9 years, optimal 6-8 years)
    if 6.0 <= years_exp <= 8.0:
        score += 100.0  # Optimal peak sweet spot
    elif 5.0 <= years_exp <= 9.0:
        score += 80.0   # Solid target range
    elif 4.0 <= years_exp < 5.0:
        score += 45.0   # Slightly junior but acceptable
    elif 9.0 < years_exp <= 12.0:
        score += 40.0   # Slightly senior but acceptable
    else:
        score += 10.0   # Out of band get baseline
        
    # 2. Skill matches
    skills = candidate.get('skills') or []
    for s in skills:
        s_name = s.get('name', '').lower()
        prof = s.get('proficiency', '').lower()
        duration = s.get('duration_months', 0.0)
        
        # Determine proficiency weight
        prof_weight = 1.0
        if prof == 'expert':
            prof_weight = 2.0
        elif prof == 'advanced':
            prof_weight = 1.5
        elif prof == 'intermediate':
            prof_weight = 1.0
        else:
            prof_weight = 0.5
            
        # Specific search and vector databases (Pinecone, Milvus, Qdrant, Weaviate, FAISS, ChromaDB, etc.)
        if any(v in s_name for v in ['pinecone', 'milvus', 'qdrant', 'weaviate', 'faiss', 'chromadb', 'vector db', 'vector search']):
            score += 25.0 * prof_weight + (duration * 0.1)
            
        # Embeddings & dense retrieval (embeddings, sentence-transformers, BGE, Cohere, etc.)
        if any(e in s_name for e in ['embeddings', 'sentence-transformers', 'bge', 'cohere', 'dense retrieval', 'retrieval-augmented']):
            score += 25.0 * prof_weight + (duration * 0.1)
            
        # Search & Information Retrieval (IR, semantic search, hybrid search, BM25, Lucene, Solr, Elasticsearch, OpenSearch)
        if any(sr in s_name for sr in ['information retrieval', 'hybrid search', 'semantic search', 'bm25', 'lucene', 'solr', 'elasticsearch', 'opensearch', 'search engine']):
            score += 20.0 * prof_weight + (duration * 0.1)
            
        # Evaluation infrastructure (NDCG, MRR, MAP, eval frameworks, A/B testing)
        if any(ev in s_name for ev in ['ndcg', 'mrr', 'map', 'eval', 'evaluation framework', 'ab test', 'a/b test']):
            score += 30.0 * prof_weight
            
        # Production coding & Python
        if s_name == 'python':
            score += 20.0 * prof_weight
            
        # Machine learning frameworks & fine-tuning (PyTorch, TensorFlow, Scikit-learn, LoRA, QLoRA, PEFT)
        if any(f in s_name for f in ['pytorch', 'tensorflow', 'scikit-learn', 'xgboost', 'lora', 'qlora', 'peft', 'fine-tuning']):
            score += 15.0 * prof_weight
            
        # Startup / founding fit (FastAPI)
        if s_name == 'fastapi':
            score += 15.0 * prof_weight

    # 3. Work description & title deep parsing (finding 'gems' and penalizing title chasers)
    history = candidate.get('career_history') or []
    ir_gem_bonus_count = 0
    short_tenure_count = 0
    
    for job in history:
        desc = job.get('description', '').lower()
        title = job.get('title', '').lower()
        company = job.get('company', '').lower()
        
        # Check if company is a product firm (not in consulting blacklist)
        is_consulting = any(firm in company for firm in CONSULTING_FIRMS)
        company_multiplier = 1.0 if is_consulting else 1.2
        
        # Calculate tenure of this job (in months)
        start_date = job.get('start_date', '')
        end_date = job.get('end_date', '')
        job_months = 24.0  # Default if parsing fails
        if start_date and end_date:
            try:
                start_dt = datetime.strptime(start_date, '%Y-%m-%d')
                if end_date.lower() in ['present', 'current', 'now']:
                    end_dt = datetime(2026, 6, 5)
                else:
                    end_dt = datetime.strptime(end_date, '%Y-%m-%d')
                job_months = (end_dt - start_dt).days / 30.4
            except Exception:
                pass
        
        if job_months < 18.0:
            short_tenure_count += 1

        # A. Gem Bonus 1: Deep Search, Retrieval & Recommender Achievements in Product Firms
        ir_keywords = [
            'recommendation system', 'recommender system', 'recommendation engine', 
            'recommendation model', 'search engine', 'hybrid search', 'semantic search', 
            'dense retrieval', 'vector search', 'ranking system', 're-ranking', 
            'ranking algorithm', 'information retrieval', 'search and ranking'
        ]
        if any(k in desc for k in ir_keywords):
            if ir_gem_bonus_count < 2:  # Limit max bonus
                score += 20.0 * company_multiplier
                ir_gem_bonus_count += 1
                
        # B. Gem Bonus 2: Founding Team & Startup Spirit
        startup_keywords = [
            'founding engineer', 'founding developer', 'founding team', 
            'first engineer', 'built from scratch', 'zero to one', 
            'scaled from 0', 'employee #', 'early-stage', 'early stage'
        ]
        if any(k in desc for k in startup_keywords) or any(k in title for k in startup_keywords):
            score += 25.0 * company_multiplier
            
        # C. Gem Bonus 3: Production Deployment Validation (Shipped to real users)
        prod_keywords = [
            'deployed to production', 'production deployment', 'shipped to production', 
            'real users', 'handling traffic', 'shipped product', 'active users', 
            'scale', 'latency', 'optimizing inference'
        ]
        if any(k in desc for k in prod_keywords):
            score += 15.0 * company_multiplier

    # D. Penalty: Title Chasers (frequently switching companies < 18 months)
    if short_tenure_count >= 3:
        score -= 15.0  # Title-chaser penalty

    score -= _langchain_only_penalty(candidate)
    score -= _wrong_title_penalty(candidate)
    score -= _research_only_penalty(candidate)
        
    return score

def calculate_behavioral_multiplier(candidate):
    """
    Computes a multiplier representing availability, trust, and platform activity.
    Evaluates all 23 Redrob behavioral signals to ensure professional screening.
    """
    signals = candidate.get('redrob_signals') or {}
    score_mod = 0.0
    
    # 1. profile_completeness_score (Signal 1: 0-100)
    completeness = signals.get('profile_completeness_score', 0.0)
    if completeness is not None:
        score_mod += (completeness - 50.0) * 0.2
        if completeness < 60.0:
            score_mod -= 10.0
        if completeness < 40.0:
            score_mod -= 15.0

    # Date parsing helper for signup and activity signals
    ref_dt = datetime(2026, 6, 5) # Current local time of evaluation
    
    # 2. signup_date (Signal 2: date string)
    signup = signals.get('signup_date')
    if signup:
        try:
            signup_dt = datetime.strptime(signup, '%Y-%m-%d')
            signup_age_days = (ref_dt - signup_dt).days
            if signup_age_days > 365:
                score_mod += 5.0  # Long tenure candidate
            elif signup_age_days < 60:
                score_mod += 5.0  # Freshly signed up, high potential activity
        except Exception:
            pass
            
    # 3. last_active_date (Signal 3: date string)
    last_active = signals.get('last_active_date')
    if last_active:
        try:
            active_dt = datetime.strptime(last_active, '%Y-%m-%d')
            delta_days = (ref_dt - active_dt).days
            if delta_days <= 7:
                score_mod += 20.0  # Ultra active candidate
            elif delta_days <= 30:
                score_mod += 12.0  # Active candidate
            elif delta_days <= 90:
                score_mod += 5.0   # Mildly active
            elif delta_days > 180:
                score_mod -= 35.0  # Inactive cold candidate
            elif delta_days > 120:
                score_mod -= 15.0  # Stagnant candidate
        except Exception:
            pass
            
    # 4. open_to_work_flag (Signal 4: bool)
    open_to_work = signals.get('open_to_work_flag')
    if open_to_work is True:
        score_mod += 15.0
    elif open_to_work is False:
        score_mod -= 5.0
        
    # 5. profile_views_received_30d (Signal 5: integer >= 0)
    views = signals.get('profile_views_received_30d', 0)
    if views is not None:
        if views > 50:
            score_mod += 8.0
        elif views > 20:
            score_mod += 4.0
        elif views > 5:
            score_mod += 2.0
            
    # 6. applications_submitted_30d (Signal 6: integer >= 0)
    apps = signals.get('applications_submitted_30d', 0)
    if apps is not None:
        if apps > 10:
            score_mod += 6.0
        elif apps > 2:
            score_mod += 3.0
            
    # 7. recruiter_response_rate (Signal 7: 0.0-1.0)
    resp_rate = signals.get('recruiter_response_rate')
    if resp_rate is not None:
        if resp_rate >= 0.85:
            score_mod += 15.0
        elif resp_rate >= 0.60:
            score_mod += 8.0
        elif resp_rate >= 0.40:
            score_mod += 3.0
        elif resp_rate < 0.20:
            score_mod -= 25.0
        elif resp_rate < 0.05:
            score_mod -= 40.0
            
    # 8. avg_response_time_hours (Signal 8: number >= 0)
    resp_time = signals.get('avg_response_time_hours')
    if resp_time is not None:
        if resp_time <= 4.0:
            score_mod += 12.0
        elif resp_time <= 24.0:
            score_mod += 8.0
        elif resp_time <= 72.0:
            score_mod += 3.0
        elif resp_time > 240.0:
            score_mod -= 20.0
        elif resp_time > 120.0:
            score_mod -= 10.0
            
    # 9. skill_assessment_scores (Signal 9: dict[str, 0-100])
    assessments = signals.get('skill_assessment_scores') or {}
    skill_mod = 0.0
    for skill_name, val in assessments.items():
        if val is None:
            continue
        sn = skill_name.lower()
        if any(kw in sn for kw in ['embeddings', 'vector', 'retrieval', 'ndcg', 'mrr', 'map', 'python', 'pinecone', 'milvus', 'weaviate', 'opensearch', 'bm25', 'learning to rank', 'fine-tuning llms', 'peft', 'langchain', 'haystack']):
            if val >= 85.0:
                skill_mod += 12.0
            elif val >= 70.0:
                skill_mod += 8.0
            elif val >= 50.0:
                skill_mod += 4.0
            elif val < 40.0:
                skill_mod -= 10.0
    score_mod += max(-20.0, min(24.0, skill_mod))  # Bound assessment influence
                
    # 10. connection_count (Signal 10: integer >= 0)
    connections = signals.get('connection_count', 0)
    if connections is not None:
        if connections > 500:
            score_mod += 6.0
        elif connections > 200:
            score_mod += 3.0
        elif connections > 50:
            score_mod += 1.0
        elif connections < 10:
            score_mod -= 3.0
        
    # 11. endorsements_received (Signal 11: integer >= 0)
    endorsements = signals.get('endorsements_received', 0)
    if endorsements is not None:
        if endorsements > 50:
            score_mod += 6.0
        elif endorsements > 20:
            score_mod += 3.0
        elif endorsements > 5:
            score_mod += 1.0
            
    # 12. notice_period_days (Signal 12: 0-180)
    notice = signals.get('notice_period_days')
    if notice is not None:
        if notice == 0:
            score_mod += 25.0  # Immediate joiners are premium
        elif notice <= 15:
            score_mod += 20.0
        elif notice <= 30:
            score_mod += 15.0
        elif notice <= 60:
            score_mod += 5.0
        elif notice >= 120:
            score_mod -= 35.0
        elif notice >= 90:
            score_mod -= 20.0
            
    # 13. expected_salary_range_inr_lpa (Signal 13: expected_salary_range_inr_lpa.min / .max)
    sal = signals.get('expected_salary_range_inr_lpa') or {}
    max_sal = sal.get('max')
    if max_sal is not None and max_sal > 0:
        if max_sal > 80.0:
            score_mod -= 15.0
        elif max_sal > 60.0:
            score_mod -= 5.0
        elif max_sal < 20.0:
            score_mod += 12.0
        elif max_sal < 35.0:
            score_mod += 8.0
            
    # 14. preferred_work_mode (Signal 14: onsite/hybrid/remote/flexible)
    mode = signals.get('preferred_work_mode', '')
    if mode:
        mode = mode.lower()
        if mode == 'hybrid':
            score_mod += 15.0
        elif mode == 'flexible':
            score_mod += 10.0
        elif mode == 'onsite':
            score_mod += 8.0
        elif mode == 'remote':
            score_mod -= 15.0  # remote is penalized as Noida/Pune hybrid is required
            
    # 15. willing_to_relocate (Signal 15: bool)
    willing_relocate = signals.get('willing_to_relocate')
    
    profile = candidate.get('profile', {})
    loc = (profile.get('location') or '').lower()
    country = (profile.get('country') or '').lower()
    is_pune_noida = 'pune' in loc or 'noida' in loc
    
    # Check if candidate is from Tier-1 cities or general regions
    is_tier1 = any(city in loc for city in ['bangalore', 'bengaluru', 'hyderabad', 'mumbai', 'delhi', 'gurgaon', 'gurugram', 'ncr', 'chennai', 'pune', 'noida'])
    is_india = 'india' in country or 'india' in loc or ',' in loc or is_tier1
    
    if is_pune_noida:
        score_mod += 25.0  # Already local, premium fit
    elif is_india and is_tier1:
        if willing_relocate is True:
            score_mod += 12.0
        elif willing_relocate is False:
            score_mod -= 20.0
    elif is_india:
        if willing_relocate is True:
            score_mod += 5.0
        elif willing_relocate is False:
            score_mod -= 25.0
    else:
        if willing_relocate is True:
            score_mod -= 10.0
        elif willing_relocate is False:
            score_mod -= 35.0
            
    # 16. github_activity_score (Signal 16: -1 to 100)
    github = signals.get('github_activity_score', -1)
    if github is not None:
        if github > 80:
            score_mod += 18.0
        elif github > 50:
            score_mod += 10.0
        elif github > 20:
            score_mod += 5.0
        elif github == -1:
            score_mod -= 5.0  # Penalty for missing GitHub link
            
    # 17. search_appearance_30d (Signal 17: integer >= 0)
    searches = signals.get('search_appearance_30d', 0)
    if searches is not None:
        if searches > 300:
            score_mod += 6.0
        elif searches > 100:
            score_mod += 3.0
        elif searches > 20:
            score_mod += 1.0
            
    # 18. saved_by_recruiters_30d (Signal 18: integer >= 0)
    saved = signals.get('saved_by_recruiters_30d', 0)
    if saved is not None:
        if saved > 8:
            score_mod += 10.0
        elif saved > 3:
            score_mod += 5.0
        elif saved >= 1:
            score_mod += 2.0
            
    # 19. interview_completion_rate (Signal 19: 0.0-1.0)
    comp_rate = signals.get('interview_completion_rate')
    if comp_rate is not None:
        if comp_rate >= 0.90:
            score_mod += 15.0
        elif comp_rate >= 0.75:
            score_mod += 8.0
        elif comp_rate < 0.25:
            score_mod -= 35.0
        elif comp_rate < 0.50:
            score_mod -= 20.0
            
    # 20. offer_acceptance_rate (Signal 20: -1 to 1.0)
    acc_rate = signals.get('offer_acceptance_rate')
    if acc_rate is not None:
        if acc_rate >= 0.80:
            score_mod += 12.0
        elif acc_rate >= 0.50:
            score_mod += 6.0
        elif acc_rate < 0.30 and acc_rate >= 0.0:
            score_mod -= 15.0
            
    # 21. verified_email (Signal 21: bool)
    ver_email = signals.get('verified_email')
    if ver_email is True:
        score_mod += 3.0
    elif ver_email is False:
        score_mod -= 5.0
        
    # 22. verified_phone (Signal 22: bool)
    ver_phone = signals.get('verified_phone')
    if ver_phone is True:
        score_mod += 3.0
    elif ver_phone is False:
        score_mod -= 5.0
        
    # 23. linkedin_connected (Signal 23: bool)
    li_connected = signals.get('linkedin_connected')
    if li_connected is True:
        score_mod += 4.0
    elif li_connected is False:
        score_mod -= 3.0
        
    multiplier = max(0.3, 1.0 + (score_mod / 100.0))
    return multiplier

def generate_reasoning(candidate, rank):
    """
    Profile-grounded reasoning: cites only fields present in the candidate JSON.
    Structure varies by rank band to avoid templated output.
    """
    profile = candidate.get('profile') or {}
    exp = profile.get('years_of_experience', 0)
    title = profile.get('current_title', 'Engineer')
    loc = profile.get('location', 'India')
    signals = candidate.get('redrob_signals') or {}

    jd_skills = _jd_relevant_skills(candidate, max_n=3)
    if jd_skills:
        skill_bits = []
        for name, prof, dur in jd_skills:
            if prof and dur:
                skill_bits.append(f"{name} ({prof}, {int(dur)}mo)")
            elif prof:
                skill_bits.append(f"{name} ({prof})")
            else:
                skill_bits.append(name)
        skills_phrase = ", ".join(skill_bits)
    else:
        skills_phrase = "limited explicit vector/IR skills on profile"

    ir_evidence = _career_ir_evidence(candidate)
    career_phrase = ""
    if ir_evidence:
        career_phrase = f" Career history cites search/IR work at {ir_evidence[0]}."

    notice = signals.get('notice_period_days', 60)
    notice_phrase = "immediate joiner" if notice == 0 else f"{notice}-day notice"

    resp = signals.get('recruiter_response_rate')
    resp_phrase = ""
    if resp is not None:
        resp_phrase = f" Recruiter response rate {int(resp * 100)}%."

    loc_lower = loc.lower()
    if 'pune' in loc_lower or 'noida' in loc_lower:
        loc_phrase = f"Based in {loc} (target location)."
    elif signals.get('willing_to_relocate'):
        loc_phrase = f"Based in {loc}, willing to relocate to Pune/Noida."
    else:
        loc_phrase = f"Based in {loc}."

    if rank <= 10:
        return (
            f"Top-tier fit: {title} with {exp} years experience; profile lists {skills_phrase}."
            f"{career_phrase} {loc_phrase} Available on {notice_phrase}.{resp_phrase}"
        ).strip()
    if rank <= 50:
        gaps = []
        if not jd_skills:
            gaps.append("sparse JD-aligned skills")
        if not ir_evidence:
            gaps.append("no explicit product IR history")
        gap_text = f" Gaps: {', '.join(gaps)}." if gaps else ""
        return (
            f"Solid match as {title} ({exp} yrs) with {skills_phrase}."
            f"{career_phrase} {loc_phrase} {notice_phrase}.{gap_text}"
        ).strip()
    return (
        f"Peripheral fit: {title}, {exp} years; strongest signals are {skills_phrase}."
        f" {loc_phrase} {notice_phrase}; ranked lower due to weaker retrieval/ranking depth."
    ).strip()

def score_candidate(candidate):
    """
    Computes a final ranking score by multiplying tech fit by behavioral multiplier.
    Returns: a float score.
    """
    tech_score = calculate_technical_fit(candidate)
    behavioral_mult = calculate_behavioral_multiplier(candidate)
    return float(round(tech_score * behavioral_mult, 4))
