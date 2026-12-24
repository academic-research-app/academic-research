#!/bin/sh
# Builds dist/academic-research_<version>_all.deb. Needs only dpkg-deb.
set -eu
cd "$(dirname "$0")/.."
version=$(sed -n "s/^__version__ = '\(.*\)'$/\1/p" academic_research/__init__.py)
test -n "$version"
date=$(git log -1 --format=%cD 2>/dev/null || date -R)
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
chmod 755 "$root"
share="$root/usr/share"
app="$share/academic-research/academic_research"
doc="$share/doc/academic-research"

install -d "$app/icons" "$app/locale" "$app/synonyms" "$doc" "$root/usr/bin" "$root/DEBIAN" \
    "$share/applications" "$share/icons/hicolor/scalable/apps"
install -m 644 academic_research/*.py academic_research/*.desktop "$app"
for part in icons locale synonyms; do
    install -m 644 academic_research/$part/* "$app/$part"
done
install -m 644 academic_research/academic-research.desktop "$share/applications"
install -m 644 academic_research/icons/academic-research.svg "$share/icons/hicolor/scalable/apps"

cat > "$root/usr/bin/academic-research" <<'PY'
#!/usr/bin/python3
import sys

sys.path.insert(0, '/usr/share/academic-research')

from academic_research.app import main

sys.exit(main())
PY
chmod 755 "$root/usr/bin/academic-research"

cat > "$doc/copyright" <<'TXT'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: academic-research
Source: https://github.com/academic-research-app/academic-research

Files: *
Copyright: 2026 Diego Ribeiro de Souza
License: GPL-3.0-or-later
 This program is free software: you can redistribute it and/or modify it under
 the terms of the GNU General Public License as published by the Free Software
 Foundation, either version 3 of the License, or (at your option) any later version.
 .
 On Debian systems, the full text of the license is in /usr/share/common-licenses/GPL-3.
TXT
printf 'academic-research (%s) stable; urgency=medium\n\n  * See https://github.com/academic-research-app/academic-research/releases\n\n -- Diego Ribeiro de Souza <140985076+DiegoRibeirodeSouza@users.noreply.github.com>  %s\n' \
    "$version" "$date" | gzip -9n > "$doc/changelog.gz"
install -m 644 CHANGELOG.md "$doc/NEWS.md"
chmod 644 "$doc/copyright" "$doc/changelog.gz"

cat > "$root/DEBIAN/postinst" <<'SH'
#!/bin/sh
set -e
if [ "$1" = configure ] && command -v py3compile >/dev/null; then
    py3compile -p academic-research /usr/share/academic-research
fi
SH
cat > "$root/DEBIAN/prerm" <<'SH'
#!/bin/sh
set -e
if command -v py3clean >/dev/null; then
    py3clean -p academic-research
fi
SH
chmod 755 "$root/DEBIAN/postinst" "$root/DEBIAN/prerm"

cat > "$root/DEBIAN/control" <<TXT
Package: academic-research
Version: $version
Section: science
Priority: optional
Architecture: all
Maintainer: Diego Ribeiro de Souza <140985076+DiegoRibeirodeSouza@users.noreply.github.com>
Installed-Size: $(du -k -s "$root/usr" | cut -f1)
Depends: python3 (>= 3.11), python3-pyside6.qtcore, python3-pyside6.qtgui, python3-pyside6.qtwidgets, python3-pyside6.qtsvg, python3-snowballstemmer, poppler-utils, libpoppler-glib8t64 | libpoppler-glib8, libcairo2
Recommends: qt6-wayland, tesseract-ocr
Suggests: zotero, texstudio
Homepage: https://github.com/academic-research-app/academic-research
Description: search your PDFs and cite them in LaTeX with the right page
 Academic Research is a desktop application for people who write papers,
 theses and books in LaTeX and keep their sources in Zotero or in folders.
 .
 It searches the full text of the PDFs, shows each passage on its page, copies
 it as a ready LaTeX quotation with the citation key and the printed page
 number, adds missing entries to the .bib file and compares every direct
 quotation of a manuscript with the original PDF.
 .
 Everything runs on the computer itself: no account, no network, no AI.
TXT
(cd "$root" && find usr -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums && chmod 644 DEBIAN/md5sums)

mkdir -p dist
dpkg-deb --root-owner-group -Zxz --build "$root" "dist/academic-research_${version}_all.deb"
