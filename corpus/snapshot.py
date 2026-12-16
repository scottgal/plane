"""Pin owned GitHub default branches outside the project. No checkout or builds."""
import concurrent.futures
import json
import os
from pathlib import Path
import subprocess
import sys

os.umask(0o077)
ROOT = Path.home() / '.plane'
ROOT.mkdir(exist_ok=True)
BASE = Path(__file__).resolve().parents[2]


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout.strip()


def inventory():
    query = '''query($endCursor:String) { viewer { login repositories(first:100,
        ownerAffiliations:[OWNER], after:$endCursor) {totalCount pageInfo {hasNextPage endCursor}
        nodes {name defaultBranchRef{name target{oid}} isPrivate isFork} } } }'''
    pages = json.loads(run('gh','api','graphql','--paginate','--slurp','-f','query='+query))
    viewer = pages[0]['data']['viewer']
    nodes = [r for page in pages for r in page['data']['viewer']['repositories']['nodes']]
    assert len(nodes) == viewer['repositories']['totalCount']
    return viewer['login'], nodes


def pin(repo):
    name = repo['name']
    ref = repo['defaultBranchRef']
    item = dict(name=name, private=repo['isPrivate'], fork=repo['isFork'])
    if not ref:
        return dict(item,status='empty')
    oid = ref['target']['oid']
    item.update(oid=oid, branch=ref['name'])
    cache = ROOT / owner / (name+'.git')
    for candidate in [BASE / name, cache]:
        if candidate.exists() and subprocess.run(['git','-C',candidate,'cat-file','-e',oid+'^{commit}'],
                                                capture_output=True).returncode == 0:
            return dict(item,path=str(candidate),status='ready')
    try:
        if not cache.exists():
            run('git','init','--bare',cache)
        run('git','-C',cache,'-c','credential.helper=', '-c','credential.helper=!gh auth git-credential',
            'fetch','--no-tags','--depth=1','https://github.com/'+owner+'/'+name+'.git',oid)
        run('git','-C',cache,'update-ref','refs/heads/snapshot',oid)
        return dict(item,path=str(cache),status='ready')
    except subprocess.CalledProcessError as exc:
        print(name,exc.stderr[-250:],file=sys.stderr)
        return dict(item,status='failed')


if __name__ == '__main__':
    owner, repos = inventory()
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        jobs = [pool.submit(pin,r) for r in repos]
        entries = []
        for job in concurrent.futures.as_completed(jobs):
            entry = job.result()
            entries.append(entry)
            print(entry['name'], entry['status'], flush=True)
            tmp = ROOT / 'snapshot.tmp'
            tmp.write_text(json.dumps(dict(owner=owner, repos=entries, total=len(repos)),indent=2))
            tmp.replace(ROOT / 'snapshot.json')
