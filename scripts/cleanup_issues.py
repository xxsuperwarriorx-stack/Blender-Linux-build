#!/usr/bin/env python3
"""Delete completed CFQ request issues after the A session has drained."""
import json, os, pathlib, time, urllib.request, urllib.error

repo=os.environ["GITHUB_REPOSITORY"]
token=os.environ["GITHUB_TOKEN"]
summary_path=pathlib.Path("worker-output/session_summary.json")
if not summary_path.exists():
    print("[CF cleanup] No session summary; nothing to delete.")
    raise SystemExit(0)
summary=json.loads(summary_path.read_text())
numbers=summary.get("result_issue_numbers", [])
if not numbers:
    print("[CF cleanup] No processed request issues.")
    raise SystemExit(0)

def request(url, payload=None):
    data=None if payload is None else json.dumps(payload).encode()
    req=urllib.request.Request(url,data=data,method="POST" if data else "GET")
    req.add_header("Authorization",f"Bearer {token}")
    req.add_header("Accept","application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version","2022-11-28")
    if data: req.add_header("Content-Type","application/json")
    with urllib.request.urlopen(req,timeout=30) as response:
        return json.loads(response.read() or b"{}")

# Give B time to package its per-request artifact and acknowledge receipt.
pending=set(int(n) for n in numbers)
deadline=time.monotonic()+240
while pending and time.monotonic()<deadline:
    for number in list(pending):
        try:
            comments=request(f"https://api.github.com/repos/{repo}/issues/{number}/comments?per_page=100")
            if any(c.get("body","").startswith("CF_B_DONE ") for c in comments):
                pending.remove(number)
        except Exception as exc:
            print(f"[CF cleanup] Could not check B acknowledgement for issue #{number}: {exc}")
    if pending: time.sleep(10)

for number in sorted(set(int(n) for n in numbers)):
    try:
        issue=request(f"https://api.github.com/repos/{repo}/issues/{number}")
        node_id=issue["node_id"]
        query="mutation($id: ID!) { deleteIssue(input: {issueId: $id}) { clientMutationId } }"
        result=request("https://api.github.com/graphql",{"query":query,"variables":{"id":node_id}})
        if result.get("errors"):
            raise RuntimeError(json.dumps(result["errors"]))
        if not result.get("data",{}).get("deleteIssue"):
            raise RuntimeError("GraphQL did not confirm deleteIssue")
        print(f"[CF cleanup] Deleted request issue #{number}.")
    except urllib.error.HTTPError as exc:
        detail=exc.read().decode("utf-8","replace")
        print(f"::warning::Could not delete request issue #{number} (HTTP {exc.code}): {detail}")
    except Exception as exc:
        print(f"::warning::Could not delete request issue #{number}: {exc}")
if pending:
    print("[CF cleanup] B acknowledgement timed out for: "+", ".join(f"#{n}" for n in sorted(pending))+"; deletion was still attempted.")
