import json
import re

def scan():
    candidates_path = './challenge_assets/candidates.jsonl'
    stats = {
        'total': 0,
        'exp_title_lead': 0,
        'exp_title_senior': 0,
        'neg_salary': 0,
        'notice': 0,
        'impossible_skill': 0,
        'expert_0_months': 0,
        'founding_year': 0,
        'rates_out_of_bounds': 0,
        'salary_structure': 0,
        'github_out_of_bounds': 0,
        'connections_negative': 0,
        'endorsements_negative': 0,
        'views_negative': 0,
        'apps_negative': 0,
        'searches_negative': 0,
        'saved_negative': 0,
        'profile_completeness_out_of_bounds': 0
    }
    
    with open(candidates_path, 'r', encoding='utf-8') as f:
        for line in f:
            if not line.strip():
                continue
            stats['total'] += 1
            c = json.loads(line)
            p = c.get('profile') or {}
            s = c.get('redrob_signals') or {}
            y = p.get('years_of_experience', 0.0)
            title = p.get('current_title', '').lower()
            history = c.get('career_history') or []
            skills = c.get('skills') or []
            
            # 1. Experience vs Title check
            # Leadership titles
            if y < 3.0 and any(w in title for w in ['lead', 'principal', 'director', 'vp', 'chief', 'cto', 'architect', 'founder', 'co-founder']):
                stats['exp_title_lead'] += 1
            # Senior titles
            if y < 2.0 and 'senior' in title:
                stats['exp_title_senior'] += 1
                
            # 2. Expected Salary checks
            sal = s.get('expected_salary_range_inr_lpa') or {}
            min_sal = sal.get('min', 0.0)
            max_sal = sal.get('max', 0.0)
            if min_sal < 0 or max_sal < 0 or max_sal < min_sal:
                stats['neg_salary'] += 1
            if (min_sal == 0 and max_sal > 0) or (max_sal == 0 and min_sal > 0):
                stats['salary_structure'] += 1
                
            # 3. Notice Period check
            notice = s.get('notice_period_days', 0)
            if notice < 0 or notice > 180:
                stats['notice'] += 1
                
            # 4. Impossible skill duration check
            total_months = y * 12
            imp_skill = False
            expert_count = 0
            for sk in skills:
                dur = sk.get('duration_months', 0.0)
                prof = sk.get('proficiency', '').lower()
                if dur > total_months + 1.0:
                    imp_skill = True
                if prof in ['advanced', 'expert'] and dur == 0:
                    expert_count += 1
            if imp_skill:
                stats['impossible_skill'] += 1
            if expert_count >= 5:
                stats['expert_0_months'] += 1
                
            # 5. Founding year check
            found_anomaly = False
            for job in history:
                comp = job.get('company', '')
                m = re.search(r'\b(19\d{2}|20\d{2})\b', comp)
                if m:
                    founded = int(m.group(1))
                    sd = job.get('start_date')
                    if sd:
                        try:
                            sy = int(sd.split('-')[0])
                            if sy < founded:
                                found_anomaly = True
                        except:
                            pass
            if found_anomaly:
                stats['founding_year'] += 1
                
            # 6. Rates out of bounds
            rr = s.get('recruiter_response_rate')
            ic = s.get('interview_completion_rate')
            oa = s.get('offer_acceptance_rate')
            if rr is not None and (rr < 0.0 or rr > 1.0):
                stats['rates_out_of_bounds'] += 1
            if ic is not None and (ic < 0.0 or ic > 1.0):
                stats['rates_out_of_bounds'] += 1
            if oa is not None and (oa != -1 and (oa < 0.0 or oa > 1.0)):
                stats['rates_out_of_bounds'] += 1
                
            # 7. Other fields check
            github = s.get('github_activity_score')
            if github is not None and (github < -1 or github > 100):
                stats['github_out_of_bounds'] += 1
            
            pc = s.get('profile_completeness_score')
            if pc is not None and (pc < 0 or pc > 100):
                stats['profile_completeness_out_of_bounds'] += 1
                
            if s.get('connection_count', 0) < 0:
                stats['connections_negative'] += 1
            if s.get('endorsements_received', 0) < 0:
                stats['endorsements_negative'] += 1
            if s.get('profile_views_received_30d', 0) < 0:
                stats['views_negative'] += 1
            if s.get('applications_submitted_30d', 0) < 0:
                stats['apps_negative'] += 1
            if s.get('search_appearance_30d', 0) < 0:
                stats['searches_negative'] += 1
            if s.get('saved_by_recruiters_30d', 0) < 0:
                stats['saved_negative'] += 1

    print(json.dumps(stats, indent=2))

if __name__ == '__main__':
    scan()
