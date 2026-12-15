import os
import re
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone

import requests

TOKEN = os.getenv('GH_PAT') or os.getenv('GITHUB_TOKEN') or ''
headers = {'Accept': 'application/vnd.github.v3+json'}
if TOKEN:
    headers['Authorization'] = f'token {TOKEN}'

PHT = timezone(timedelta(hours=8))
now_pht = datetime.now(PHT)
today_str = now_pht.strftime('%Y-%m-%d')
yesterday_iso = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()

NO_COMMITS_LINE = '*No commits recorded across repositories today.*'

content = ''
existing_shas = set()
has_today_header = False
if os.path.exists('audit.md'):
    try:
        with open('audit.md', 'r', encoding='utf-8') as file:
            content = file.read()
        existing_shas = set(re.findall(r'`([0-9a-f]{7})`', content))
        has_today_header = f'## Activity for {today_str}' in content
    except OSError as exc:
        print(f'Warning: Could not read audit.md for deduplication: {exc}')

include_private = os.getenv('INCLUDE_PRIVATE', '').strip().lower() in {'1', 'true', 'yes'}
visibility_param = '' if include_private else '&visibility=public'
since_param = urllib.parse.quote(yesterday_iso, safe='')

repos = []
fetch_error = None
try:
    response = requests.get(
        f'https://api.github.com/user/repos?per_page=100&sort=updated{visibility_param}',
        headers=headers,
        timeout=15,
    )
    if response.status_code == 200:
        repos = response.json()
    else:
        fetch_error = f'GitHub API returned {response.status_code}'
        print(f'Error: {fetch_error} - {response.text[:200]}', file=sys.stderr)
        sys.exit(1)
except requests.RequestException as exc:
    fetch_error = f'Network error fetching repositories: {exc}'
    print(f'Error: {fetch_error}', file=sys.stderr)
    sys.exit(1)

new_commits_by_repo = {}
for repo in repos:
    if not include_private and repo.get('private'):
        continue
    repo_full_name = repo.get('full_name')
    if not repo_full_name:
        continue

    commits_url = f'https://api.github.com/repos/{repo_full_name}/commits?since={since_param}'
    try:
        commits_response = requests.get(commits_url, headers=headers, timeout=15)
        if commits_response.status_code != 200:
            continue
        commits = commits_response.json()
    except requests.RequestException as exc:
        print(f'Warning: Skipping {repo_full_name}: {exc}')
        continue

    if not isinstance(commits, list):
        continue

    repo_commits = []
    for commit in commits:
        sha = (commit.get('sha') or '')[:7]
        if sha and sha not in existing_shas:
            raw_msg = (commit.get('commit') or {}).get('message') or ''
            msg = (raw_msg.splitlines() or ['(empty commit message)'])[0]
            repo_commits.append((sha, msg))
            existing_shas.add(sha)

    if repo_commits:
        new_commits_by_repo[repo.get('name', repo_full_name)] = repo_commits

if new_commits_by_repo:
    # Remove placeholder line if an earlier run today logged no commits yet.
    today_header = f'## Activity for {today_str}'
    if has_today_header and NO_COMMITS_LINE in content:
        header_idx = content.rfind(today_header)
        before_today = content[:header_idx]
        today_section = content[header_idx:].replace(f'{NO_COMMITS_LINE}\n', '').replace(NO_COMMITS_LINE, '').rstrip('\n') + '\n'
        with open('audit.md', 'w', encoding='utf-8') as file:
            file.write(before_today + today_section)

    with open('audit.md', 'a', encoding='utf-8') as file:
        if not has_today_header:
            file.write(f'\n{today_header}\n\n')

        for repo_name, commits in new_commits_by_repo.items():
            file.write(f'### 📁 {repo_name}\n')
            for sha, msg in commits:
                file.write(f'- `{sha}`: {msg}\n')
            file.write('\n')
elif not has_today_header:
    with open('audit.md', 'a', encoding='utf-8') as file:
        file.write(f'\n## Activity for {today_str}\n\n')
        file.write(f'{NO_COMMITS_LINE}\n')
        if fetch_error:
            file.write(f'\n<!-- {fetch_error} -->\n')
else:
    print('No new activity to write.')
