"""Fast-forward only. Never check out, import or execute code from the remote."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import time
from datetime import datetime
from .__main__ import INDEX, PREFIX, load_index, publish
from .backfill import progress, run
from .recovery import combine
from .sources import CACHE

TARGET="ssh://git@ssh.github.com:443/Steven-sft/geo-paper-tracker.git"
STATE=CACHE/"worker-feed.js"
FEED="site/feed.js"


def merge(remote,local,include_new=False):
    """Remote metadata wins unless a new discovery scan was explicitly supplied."""
    newer=include_new and local["updated"]>remote["updated"]
    base,other=(local,remote) if newer else (remote,local)
    rows={p["doi"]:p for p in base["papers"]}
    for p in other["papers"]:
        if p["doi"] in rows:
            combine(rows[p["doi"]],p)
        elif include_new:
            rows[p["doi"]]=p
    result=dict(base,papers=list(rows.values()))
    if local.get("progress",{}).get("refreshed","")>=remote.get("progress",{}).get("refreshed",""):
        result["cursor"]=local.get("cursor",0)
    return result


def save(data,path):
    rows={p["doi"]:p for p in data["papers"]}
    publish(rows,data,data["health"],data["start"],datetime.fromisoformat(data["updated"]),
            data["added"],path,quiet=True)


def checked(blob):
    if not blob.startswith(PREFIX.encode()) or not blob.endswith(b";\n"):
        raise ValueError("Unexpected feed format")
    data=json.loads(blob[len(PREFIX):-2])
    if not data.get("papers") or "updated" not in data:
        raise ValueError("Empty feed")
    if any(any(k.startswith("_") for k in p) or not p.get("dateSource") for p in data["papers"]):
        raise ValueError("Private fields or missing date source")
    return data


def same(remote,local):
    def without_clock(data):
        return {key:val for key,val in data.items() if key not in ("progress","cursor")}
    return without_clock(remote)==without_clock(local)


class Git:
    def __init__(self,cloud=False):
        self.env=dict(os.environ,GIT_TERMINAL_PROMPT="0")
        for key in ("GIT_DIR","GIT_WORK_TREE","GIT_COMMON_DIR","GIT_OBJECT_DIRECTORY"):
            self.env.pop(key,None)
        self.remote="origin" if cloud else TARGET
        self.cloud=cloud
        self.folder=Path(".") if cloud else CACHE/"publisher.git"
        CACHE.mkdir(exist_ok=True)
        if not cloud:
            ssh_dir=Path.home()/".ssh"
            key=ssh_dir/"geoscope-publish-ed25519"
            known=ssh_dir/"geoscope-github-hosts"
            ssh=Path(os.environ["SystemRoot"])/"System32/OpenSSH/ssh.exe"
            if not all(f.is_file() for f in [key,known,ssh]):
                raise OSError("No repository deploy key")
            self.env["GIT_SSH_COMMAND"]=shlex.join([ssh.as_posix(),"-F","NUL","-i",key.as_posix(),
                "-o","UserKnownHostsFile="+known.as_posix(),"-o","BatchMode=yes","-o","ConnectTimeout=12",
                "-o","IdentitiesOnly=yes","-o","StrictHostKeyChecking=yes"])
            self.env["GIT_SSH_VARIANT"]="ssh"
            if not self.folder.exists():
                subprocess.run(["git","init","--bare","-q",self.folder],check=True,timeout=20)
        self.env["GIT_INDEX_FILE"]=str((CACHE/("git-index-"+str(os.getpid()))).resolve())

    def call(self,*args,content=None):
        cmd=["git","-C",str(self.folder),"-c","core.hooksPath="+str((CACHE/"no-hooks").resolve()),"-c","user.name=GeoScope",
             "-c","user.email=geoscope@users.noreply.github.com",*args]
        return subprocess.run(cmd,env=self.env,input=content,capture_output=True,check=True,timeout=160).stdout

    def snapshot(self):
        self.call("fetch","--no-tags","--depth=1",self.remote,"refs/heads/main")
        parent=self.call("rev-parse","FETCH_HEAD").decode().strip()
        return parent,checked(self.call("show",parent+":"+FEED))

    def commit(self,parent,content):
        data=checked(content)
        info=progress(data["papers"])
        sha=self.call("hash-object","-w","--stdin",content=content).decode().strip()
        self.call("read-tree",parent)
        self.call("update-index","--add","--cacheinfo","100644",sha,FEED)
        tree=self.call("write-tree").decode().strip()
        msg=f"Update readings {info['complete']}/{info['total']} and figures {info['explained']}/{info['figures']}"
        commit=self.call("commit-tree",tree,"-p",parent,"-m",msg).decode().strip()
        diff=self.call("diff-tree","--no-commit-id","-r","--name-only",parent,commit).splitlines()
        if diff!=[FEED.encode()]:
            raise ValueError("Only the public feed may change")
        return commit

    def send(self,path):
        incoming=load_index(path)
        for attempt in range(3):
            parent,remote=self.snapshot()
            proposal=merge(remote,incoming,include_new=self.cloud)
            save(proposal,path)
            new=checked(path.read_bytes())
            # Re-read pristine remote because 'merge' augments the supplied rows in place.
            old=checked(self.call("show",parent+":"+FEED))
            if same(old,new):
                path.write_bytes(self.call("show",parent+":"+FEED))
                print("Already up to date")
                return
            if not self.cloud and "progress" not in old:
                raise ValueError("Deploy the reading queue before enabling local publication")
            commit=self.commit(parent,path.read_bytes())
            try:
                self.call("push",self.remote,commit+":refs/heads/main")
                print("Published",commit,flush=True)
                return
            except subprocess.CalledProcessError:
                if attempt==2:
                    raise
                time.sleep(4)
        raise RuntimeError("Could not publish")

    def close(self):
        Path(self.env["GIT_INDEX_FILE"]).unlink(missing_ok=True)


def local(import_only=False,seconds=1320):
    """Keep the work file independent of both the Git checkout and daily scanner."""
    repo=None
    try:
        repo=Git()
        _,remote=repo.snapshot()
    except (OSError,subprocess.SubprocessError) as e:
        print("Remote unavailable, keeping local progress",type(e).__name__,flush=True)
        if repo:
            repo.close()
        repo=None
        remote=load_index()
    try:
        if STATE.exists():
            remote=merge(remote,load_index(STATE))
        run(remote,STATE,0 if import_only else 400,seconds)
        if repo:
            repo.send(STATE)
        else:
            raise RuntimeError("Results saved for the next publication attempt")
    finally:
        if repo:
            repo.close()


if __name__=="__main__":
    if os.getenv("GITHUB_ACTIONS")!="true":
        raise SystemExit("For local updates use scripts/auto_publish.py")
    git=Git(cloud=True)
    try:
        git.send(INDEX)
    finally:
        git.close()
