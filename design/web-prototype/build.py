import base64, json, os, re, shutil, sys, urllib.parse

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "src")
DIST = os.path.join(ROOT, "dist")


def read(p, mode="r"):
    with open(os.path.join(SRC, p), mode) as f:
        return f.read()


def spec(text, api_base):
    return text.replace('apiBase: ""', 'apiBase: %s' % json.dumps(api_base)).replace('apiStyle: "flask"', 'apiStyle: "spec"')


def main(api_base=None):
    html = read("index.html")
    scripts = re.findall(r'<script src="([^"]+)"></script>', html)
    css = read("css/styles.css")
    js = "\n".join(read(s) for s in scripts)

    shutil.rmtree(DIST, ignore_errors=True)
    shutil.copytree(SRC, os.path.join(DIST, "site"))
    if api_base is not None:
        p = os.path.join(DIST, "site", "js", "config.js")
        text = open(p).read()
        open(p, "w").write(spec(text, api_base))

    head_end = html.index("</head>")
    body = html[html.index("<body>") + 6:html.index("<script")]
    head = html[:head_end]
    head = re.sub(r'<link rel="stylesheet"[^>]*>\n', "", head)
    fav = read("icons/favicon.svg").strip()
    ico = base64.b64encode(read("icons/favicon.ico", "rb")).decode()
    touch = base64.b64encode(read("icons/apple-touch-icon.png", "rb")).decode()
    head = head.replace('href="icons/favicon.ico"', 'href="data:image/x-icon;base64,' + ico + '"')
    head = head.replace('href="icons/favicon.svg"', 'href="data:image/svg+xml,' + urllib.parse.quote(fav) + '"')
    head = head.replace('href="icons/apple-touch-icon.png"', 'href="data:image/png;base64,' + touch + '"')
    head = re.sub(r'<link rel="manifest"[^>]*>\n', "", head)
    js_inline = js if api_base is None else spec(js, api_base)
    single = head + "<style>\n" + css + "</style>\n</head>\n<body>\n" + body + "<script>\n" + js_inline + "</script>\n</body>\n</html>\n"
    open(os.path.join(DIST, "SkinLens.html"), "w").write(single)

    artifact = "<title>SkinLens</title>\n<meta name=\"claude:viewport-fit-sides\" content=\"cover\">\n<style>\n" + css + "</style>\n" + body + "<script>\n" + js_inline + "</script>\n"
    open(os.path.join(DIST, "artifact.html"), "w").write(artifact)
    print("dist/site/  dist/SkinLens.html  dist/artifact.html")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
