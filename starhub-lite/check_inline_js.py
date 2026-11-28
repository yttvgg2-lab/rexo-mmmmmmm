"""Syntax-check inline JavaScript in app.html with Node.js."""
from html.parser import HTMLParser
import subprocess
import sys


class ScriptCollector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "script":
            attrs = dict(attrs)
            kind = (attrs.get("type") or "text/javascript").lower()
            self.current = [] if kind in ("text/javascript", "application/javascript", "module") else None

    def handle_data(self, data):
        if self.current is not None:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "script" and self.current is not None:
            self.scripts.append("".join(self.current))
            self.current = None


def main():
    source = open("static/app.html", encoding="utf-8").read()
    parser = ScriptCollector()
    parser.feed(source)
    if not parser.scripts:
        raise SystemExit("No inline JavaScript blocks found")
    for index, script in enumerate(parser.scripts, 1):
        result = subprocess.run(["node", "--check"], input=script, text=True,
                                capture_output=True)
        if result.returncode:
            sys.stderr.write(f"Inline script {index} failed syntax check:\n")
            sys.stderr.write(result.stderr)
            raise SystemExit(result.returncode)
    print(f"Checked {len(parser.scripts)} inline JavaScript block(s).")


if __name__ == "__main__":
    main()
