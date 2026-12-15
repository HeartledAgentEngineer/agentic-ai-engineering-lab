import json
import os
import sys

log_path = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("TRANSCRIPT_PATH", "")
if not log_path:
    print("Verwendung: python search_log.py <pfad-zur-transcript.jsonl> (oder TRANSCRIPT_PATH setzen)", file=sys.stderr)
    sys.exit(2)
keywords = ["Leipzig", "Dark", "18"]

try:
    with open(log_path, 'r', encoding='utf-8') as f:
        for i, line in enumerate(f):
            try:
                data = json.loads(line)
                if data.get("type") == "USER_INPUT":
                    content = data.get("content", "")
                    if any(k.lower() in content.lower() for k in keywords):
                        print(f"--- MSG {i} ---")
                        print(content[:500] + "..." if len(content)>500 else content)
            except:
                pass
except Exception as e:
    print("Error:", e)
