"""Publish the committed project to a new, public repository on the signed-in account."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
NAME = "geo-paper-tracker"
PUBLIC = {"site", "tracker", ".github", "scripts", "tests", ".gitignore", ".gitattributes",
          "README.md", "requirements.txt", "发布到GitHub.cmd"}


def call(*args, read=False, check=True):
    proc = subprocess.run(args, check=check, stdout=subprocess.PIPE if read else None,
                          encoding="utf-8", errors="replace")
    return proc.stdout.strip() if read else proc.returncode


def prepare():
    if not (ROOT / ".git").exists():
        # Support a clean archive without picking up any extra files in the folder.
        files = [str(p.relative_to(ROOT)) for pattern in (
            "site/*.js", "site/index.html", "site/style.css", "site/mark.svg", "site/images/*.jpg",
            ".github/workflows/daily.yml", "tracker/*.py", "tests/*.py", "scripts/*.py",
            "scripts/schedule.ps1", "scripts/runner-model.sh", "README.md", "requirements.txt",
            ".gitattributes", ".gitignore", "发布到GitHub.cmd") for p in ROOT.glob(pattern) if p.is_file()]
        if "site/feed.js" not in {Path(p).as_posix() for p in files}:
            sys.exit("缺少站点索引，请先运行 python -m tracker。")
        call("git", "init", "-b", "main")
        call("git", "add", "--", *files)
        call("git", "-c", "user.name=GeoScope", "-c", "user.email=geoscope@users.noreply.github.com",
             "commit", "-q", "-m", "Initialize GeoScope")
    if call("git", "branch", "--show-current", read=True) != "main":
        sys.exit("请在本项目 main 分支运行发布。")
    paths = call("git", "-c", "core.quotePath=false", "ls-tree", "--name-only", "HEAD", read=True).splitlines()
    if set(paths) - PUBLIC or "site" not in paths:
        sys.exit("本地提交含未预期的路径，已停止发布。请核对 git ls-files。")


def publish():
    prepare()
    gh = shutil.which("gh")
    if not gh:
        local = ROOT / ".cache/gh/bin/gh.exe"
        if not local.is_file():
            sys.exit("请先从 https://cli.github.com/ 安装 GitHub CLI。")
        gh = str(local)
    if call(gh, "auth", "status", "--hostname", "github.com", "--active", check=False):
        call(gh, "auth", "login", "--hostname", "github.com", "--web", "--git-protocol", "https", "--skip-ssh-key")
    owner = call(gh, "api", "user", "--jq", ".login", read=True)
    slug = owner + "/" + NAME
    url = "https://github.com/" + slug + ".git"
    if call("git", "remote", read=True):
        if call("git", "remote", "get-url", "origin", read=True).lower() != url.lower():
            sys.exit("已有不同的远程仓库，已停止发布。")
    else:
        print("即将创建公开仓库", slug, flush=True)
        call(gh, "repo", "create", slug, "--public", "--description", "GeoScope · 地研日报 | 每日追踪四本 Nature 子刊的地理研究、数据与代码")
        call("git", "remote", "add", "origin", url)
    # Only use the CLI as a helper for this push. No global Git settings are changed.
    helper = '!' + '"' + gh.replace("\\", "/") + '" auth git-credential'
    call("git", "-c", "credential.helper=", "-c", "credential.helper=" + helper, "push", "-u", "origin", "main")
    endpoint = "repos/" + slug + "/pages"
    if call(gh, "api", endpoint, "--silent", check=False):
        call(gh, "api", "--method", "POST", endpoint, "-f", "build_type=workflow", "--silent")
    else:
        site = json.loads(call(gh, "api", endpoint, read=True))
        if site["build_type"] != "workflow":
            call(gh, "api", "--method", "PUT", endpoint, "-f", "build_type=workflow", "--silent")
    print("GitHub Pages 已配置，正在启动四刊采集和中文解读测试。", flush=True)
    run_workflow(gh, slug)
    site = json.loads(call(gh, "api", endpoint, read=True))
    print("已验证网站和论文索引", site["html_url"], flush=True)


def run_workflow(gh, slug):
    base = f"repos/{slug}/actions/workflows/daily.yml"
    for _ in range(12):
        if not call(gh, "api", base, "--silent", check=False):
            break
        time.sleep(5)
    else:
        sys.exit("GitHub 尚未识别 daily.yml，请在仓库 Actions 页面检查是否已启用。")
    def runs():
        payload = call(gh, "api", base + "/runs?event=workflow_dispatch&branch=main&per_page=10", read=True)
        return json.loads(payload)["workflow_runs"]
    known = {r["id"] for r in runs()}
    commit = call("git", "rev-parse", "HEAD", read=True)
    call(gh, "workflow", "run", "daily.yml", "--ref", "main", "-R", slug, "-f", "verify_live=true")
    for _ in range(24):
        run = next((r for r in runs() if r["id"] not in known and r["head_sha"] == commit), None)
        if run:
            print("任务进度", run["html_url"], flush=True)
            call(gh, "run", "watch", str(run["id"]), "-R", slug, "--exit-status", "--compact", "--interval", "20")
            return
        time.sleep(5)
    sys.exit("已请求实时测试，但未查到本次任务，请检查仓库 Actions 页面。")


if __name__ == "__main__":
    publish()
