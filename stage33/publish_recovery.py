"""Publish a ZIP as verified Git blobs to an explicitly authorized private branch."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

def run(repo,*args,data=None):
    return subprocess.run(['git','-C',str(repo),*args],input=data,stdout=subprocess.PIPE,check=True).stdout

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('archive',type=Path)
    parser.add_argument('remote')
    parser.add_argument('branch')
    args=parser.parse_args()
    visibility=subprocess.check_output(['gh','repo','view',args.remote,'--json','visibility','--jq','.visibility'],text=True).strip()
    if visibility!='PRIVATE':
        raise ValueError('full archive requires a private repository')
    remote='https://github.com/'+args.remote+'.git'
    ref='refs/heads/'+args.branch
    with tempfile.TemporaryDirectory(prefix='33c-backup-') as upload:
        run(upload,'init','--initial-branch='+args.branch)
        run(upload,'config','user.name','Codex Research')
        run(upload,'config','user.email','codex-research@users.noreply.github.com')
        if run(upload,'ls-remote','--heads',remote,ref):
            raise ValueError('backup branch already exists')
        total=hashlib.sha256()
        manifest={'archive':args.archive.name,'parts':[]}
        with args.archive.open('rb') as source:
            for index, chunk in enumerate(iter(lambda:source.read(24*1024*1024),b'')):
                name=f'parts/part-{index:04}'
                oid=run(upload,'hash-object','-w','--stdin',data=chunk).decode().strip()
                run(upload,'update-index','--add','--cacheinfo','100644,'+oid+','+name)
                manifest['parts'].append({'path':name,'sha256':hashlib.sha256(chunk).hexdigest(),'bytes':len(chunk)})
                total.update(chunk)
                run(upload,'commit','-m',f'Add archive part {index+1}')
                run(upload,'push',remote,'HEAD:'+ref)
        manifest['sha256']=total.hexdigest()
        oid=run(upload,'hash-object','-w','--stdin',data=(json.dumps(manifest,indent=2)+'\n').encode()).decode().strip()
        run(upload,'update-index','--add','--cacheinfo','100644,'+oid+',backup.json')
        run(upload,'commit','-m','Seal archive manifest')
        run(upload,'push',remote,'HEAD:'+ref)
        head=run(upload,'rev-parse','HEAD').decode().strip()
    with tempfile.TemporaryDirectory(prefix='33c-restore-') as target:
        run(target,'init')
        run(target,'fetch','--depth=1',remote,ref)
        assert run(target,'rev-parse','FETCH_HEAD').decode().strip()==head
        restored=json.loads(run(target,'show','FETCH_HEAD:backup.json'))
        assert restored==manifest
        digest=hashlib.sha256()
        for part in restored['parts']:
            blob=run(target,'show','FETCH_HEAD:'+part['path'])
            assert len(blob)==part['bytes'] and hashlib.sha256(blob).hexdigest()==part['sha256']
            digest.update(blob)
        assert digest.hexdigest()==restored['sha256']
    print(json.dumps({'commit':head,'branch':args.branch,'sha256':manifest['sha256'],'remote_readback':'verified'}))

if __name__=='__main__':
    main()
