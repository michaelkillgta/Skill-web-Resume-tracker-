import json
from datetime import datetime

def scan_v2():
    candidates_path = './challenge_assets/candidates.jsonl'
    stats = {
        'total': 0,
        'signup_after_active': 0,
        'job_start_after_end': 0,
        'future_date': 0,
        'overlapping_jobs_excessive': 0,
        'notice_out_of_bounds': 0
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
            history = c.get('career_history') or []
            
            # 1. Signup date after last active date
            signup_str = s.get('signup_date')
            active_str = s.get('last_active_date')
            if signup_str and active_str:
                try:
                    signup_dt = datetime.strptime(signup_str, '%Y-%m-%d')
                    active_dt = datetime.strptime(active_str, '%Y-%m-%d')
                    if signup_dt > active_dt:
                        stats['signup_after_active'] += 1
                except:
                    pass
            
            # 2. Job start after end, or future dates
            future_cutoff = datetime(2026, 6, 6)
            job_error = False
            future_error = False
            for job in history:
                sd_str = job.get('start_date')
                ed_str = job.get('end_date')
                if sd_str:
                    try:
                        sd = datetime.strptime(sd_str, '%Y-%m-%d')
                        if sd > future_cutoff:
                            future_error = True
                        if ed_str and ed_str.lower() not in ['present', 'current', 'now']:
                            ed = datetime.strptime(ed_str, '%Y-%m-%d')
                            if ed > future_cutoff:
                                future_error = True
                            if sd > ed:
                                job_error = True
                    except:
                        pass
            if job_error:
                stats['job_start_after_end'] += 1
            if future_error:
                stats['future_date'] += 1
                
            # 3. Notice period out of bounds
            notice = s.get('notice_period_days')
            if notice is not None and (notice < 0 or notice > 180):
                stats['notice_out_of_bounds'] += 1

    print(json.dumps(stats, indent=2))

if __name__ == '__main__':
    scan_v2()
