import json, os, subprocess, sys, time, urllib.parse, urllib.request
UA = "open-guji-source-fetch/1.0 (https://github.com/open-guji)"
API = "https://commons.wikimedia.org/w/api.php"
FILES = ["CADAL01023155 欽定全唐文 卷703-704.djvu", "CADAL01023156 欽定全唐文 卷705-706.djvu"]
os.makedirs("out", exist_ok=True)
info, log = [], open("out/got.log", "w")
for name in FILES:
    q = urllib.parse.urlencode({"action": "query", "format": "json", "titles": "File:" + name, "prop": "imageinfo",
                                "iiprop": "size|sha1|timestamp|url"})
    for i in range(8):
        try:
            d = json.load(urllib.request.urlopen(urllib.request.Request(API + "?" + q, headers={"User-Agent": UA}), timeout=60)); break
        except Exception as e:
            print("retry", i, e, file=sys.stderr); time.sleep(15 * (i + 1))
    pg = next(iter(d["query"]["pages"].values())); ii = pg["imageinfo"][0]
    x = {"title": pg["title"], "pagecount": ii.get("pagecount"), "sha1": ii["sha1"], "size": ii["size"],
         "timestamp": ii.get("timestamp", ""), "url": ii.get("url", "")}
    info.append(x)
    cid = name.split(" ")[0]; dest = f"out/{cid}.djvu"
    for i in range(1, 7):
        subprocess.run(["curl", "-sSL", "-m", "900", "-A", UA, "-o", dest, x["url"]])
        if os.path.getsize(dest) > 100000:
            break
        time.sleep(i * 20)
    sha = subprocess.run(["sha1sum", dest], capture_output=True, text=True).stdout.split()[0]
    log.write(f"{cid} {os.path.getsize(dest)} {sha} {'OK' if sha == x['sha1'] else 'MISMATCH'}\n"); log.flush()
    time.sleep(3)
json.dump(info, open("out/cadal_files.json", "w"), ensure_ascii=False, indent=1)
print(open("out/got.log").read())
