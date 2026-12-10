"""Admit one successful, same-workflow Pages run as a rollback artifact source."""
import argparse
import http.client
import json
import os
from pathlib import Path
import re

from documentation.bundles import decode, require

REPOSITORY = 'sproates/zooglass-website'
WORKFLOW = '.github/workflows/pages.yml'


def api(path):
    require(re.fullmatch(r'/repos/sproates/[A-Za-z0-9_.-]+/actions/runs/[1-9][0-9]*(?:/(?:jobs|artifacts)\?per_page=100)?', path), 'Unexpected recovery metadata path')
    token = os.environ.get('GH_TOKEN', '')
    # Accept bearer-token syntax, including workflow credentials; reject header controls.
    require(0 < len(token) <= 8192 and re.fullmatch(r'[A-Za-z0-9._~+/-]+=*', token),
            'A repository read token is required')
    connection = http.client.HTTPSConnection('api.github.com', timeout=30)
    try:
        connection.request('GET', path, headers={'User-Agent': 'ZooGlass-website',
                           'Accept': 'application/vnd.github+json', 'Authorization': 'Bearer ' + token})
        response = connection.getresponse()
        require(response.status == 200, 'Could not verify retained deployment provenance')
        raw = response.read(4 * 1024 * 1024 + 1)
        require(len(raw) <= 4 * 1024 * 1024, 'Recovery metadata exceeds bound')
        return decode(raw)
    finally:
        connection.close()


def verify(run_id, *, fetch=api, repository=REPOSITORY):
    require(isinstance(repository, str) and re.fullmatch(r'sproates/[A-Za-z0-9_.-]+', repository), 'Unexpected recovery repository')
    require(isinstance(run_id, str) and re.fullmatch('[1-9][0-9]{0,19}', run_id), 'Invalid recovery run ID')
    prefix = '/repos/' + repository
    run = fetch(prefix + '/actions/runs/' + run_id)
    require(isinstance(run, dict) and run.get('id') == int(run_id)
            and run.get('path') == WORKFLOW and run.get('head_branch') == 'main'
            and run.get('event') in ('push', 'workflow_dispatch')
            and run.get('status') == 'completed' and run.get('conclusion') == 'success'
            and run.get('repository', {}).get('full_name') == repository
            and run.get('head_repository', {}).get('full_name') == repository
            and isinstance(run.get('head_sha'), str) and re.fullmatch('[0-9a-f]{40}', run['head_sha']),
            'Recovery requires a successful production run in this repository and workflow')
    jobs = fetch(prefix + '/actions/runs/' + run_id + '/jobs?per_page=100')
    require(isinstance(jobs, dict) and type(jobs.get('total_count')) is int and jobs['total_count'] < 100
            and isinstance(jobs.get('jobs'), list) and len(jobs['jobs']) == jobs['total_count'], 'Incomplete recovery job list')
    deployed = [job for job in jobs['jobs'] if job.get('name') == 'deploy']
    require(len(deployed) == 1 and deployed[0].get('conclusion') == 'success', 'Recovery run did not complete Pages deployment')
    artifacts = fetch(prefix + '/actions/runs/' + run_id + '/artifacts?per_page=100')
    require(isinstance(artifacts, dict) and type(artifacts.get('total_count')) is int and artifacts['total_count'] < 100
            and isinstance(artifacts.get('artifacts'), list) and len(artifacts['artifacts']) == artifacts['total_count'],
            'Incomplete recovery artifact list')
    found = [asset for asset in artifacts['artifacts'] if asset.get('name') == 'site-recovery']
    require(len(found) == 1 and found[0].get('expired') is False
            and type(found[0].get('id')) is int and found[0]['id'] > 0, 'Retained deployment artifact is unavailable')
    return {'runId': int(run_id), 'sourceCommit': run['head_sha'], 'artifactId': found[0]['id']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--repository', default=REPOSITORY)
    args = parser.parse_args()
    result = verify(args.run_id, repository=args.repository)
    with args.output.open('x') as output:
        json.dump(result, output, sort_keys=True)
        output.write('\n')
    if os.environ.get('GITHUB_OUTPUT'):
        with Path(os.environ['GITHUB_OUTPUT']).open('a') as output:
            output.write('source=' + result['sourceCommit'] + '\n')
            output.write('artifact-id=' + str(result['artifactId']) + '\n')


if __name__ == '__main__':
    main()
