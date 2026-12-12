"""Create a portable HTML view from an already generated offline report."""
import base64
import hashlib
import mimetypes
from pathlib import Path
import re


def write_html_export(report_dir, filename):
    root = Path(report_dir).resolve()
    page = (root / "index.html").read_text(encoding="utf-8")

    def local(url, parent):
        if url.startswith(("data:", "http:", "https:", "#", "blob:")):
            return None
        file = (parent / url).resolve()
        if root not in file.parents or not file.is_file():
            raise ValueError("Missing or out-of-report export resource: " + url)
        return file

    def data_url(file):
        mime = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        return "data:" + mime + ";base64," + base64.b64encode(file.read_bytes()).decode("ascii")

    def stylesheet(match):
        file = local(match[1], root)
        if file is None:
            raise ValueError("HTML export requires local stylesheets")
        css = file.read_text(encoding="utf-8")
        def css_url(item):
            value = item[1].strip().strip("\"'")
            resource = local(value, file.parent)
            return 'url("' + data_url(resource) + '")' if resource else item[0]
        css = re.sub(r"url\(([^)]+)\)", css_url, css)
        return "<style>" + css + "</style>"

    page = re.sub(r'<link\s+rel="stylesheet"\s+href="([^"]+)"\s*/?>', stylesheet, page)
    deferred = []
    def script(match):
        file = local(match[2], root)
        if file is None:
            raise ValueError("HTML export requires local scripts")
        content = re.sub(r"</script", r"<\\/script", file.read_text(encoding="utf-8"), flags=re.I)
        block = "<script>" + content + "</script>"
        if "defer" in match[1].split():
            deferred.append(block)
            return ""
        return block
    page = re.sub(r'<script\s+([^>]*?)src="([^"]+)"[^>]*>\s*</script>', script, page)
    # Inline linked evidence/Markdown; HTML download links are handled by the self-export listener.
    def download(match):
        tag = match[0]
        if "data-download-html" in tag:
            return tag
        resource = local(match[1], root)
        return tag.replace(match[1], data_url(resource), 1) if resource else tag
    page = re.sub(r'<a\b[^>]*href="([^"]+)"[^>]*\bdownload(?:="[^"]*")?[^>]*>', download, page)
    self_export = '''<script>
(function () {
  document.querySelectorAll('[data-download-html]').forEach(function (link) {
    link.addEventListener('click', function (event) {
      event.preventDefault();
      var text = '<!DOCTYPE html>\\n' + document.documentElement.outerHTML;
      var url = URL.createObjectURL(new Blob([text], {type: 'text/html;charset=utf-8'}));
      var save = document.createElement('a'); save.href = url;
      save.download = link.getAttribute('download') || 'security-report.html';
      save.click(); setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    });
  });
})();
</script>'''
    prefix, suffix = page.rsplit("</body>", 1)
    page = prefix + "\n" + "\n".join(deferred) + "\n" + self_export + "\n</body>" + suffix
    # Authorize only these embedded scripts when the generated report has a CSP.
    def csp(match):
        policy = match[1]
        hashes = ["'sha256-" + base64.b64encode(hashlib.sha256(code.encode("utf-8")).digest()).decode("ascii") + "'"
                  for code in re.findall(r'<script>(.*?)</script>', page, flags=re.S)]
        policy = re.sub(r"script-src\s+([^;]+)", lambda item: "script-src " + item[1] + " " + " ".join(hashes), policy)
        policy = re.sub(r"font-src\s+([^;]+)", lambda item: "font-src " + item[1] + ("" if "data:" in item[1] else " data:"), policy)
        return match[0].replace(match[1], policy, 1)
    page = re.sub(r'<meta\s+http-equiv="Content-Security-Policy"\s+content="([^"]+)"\s*/?>', csp, page)
    if re.search(r'<(?:script\b[^>]*\bsrc=|link\b[^>]*\brel="stylesheet")', page):
        raise ValueError("HTML export still depends on external scripts or styles")
    destination = root / filename
    destination.write_text(page, encoding="utf-8")
    return destination
