#!/bin/bash
# Previews of the kiriOS wordmark artwork (run on the builder from the repo root):
#   bash docs/test-results/rebrand-wordmark/render-previews.sh
# Needs librsvg only (compositing is done in SVG; rsvg loads images next to the SVG only).
set -euo pipefail
O=docs/test-results/rebrand-wordmark
B=pkgs/kiri-branding
C=pkgs/kiri-calamares-config
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
# icons at real sizes, kirios / Welcome / Update, on a light and a dark strip
for s in 16 24 32 48 64 128 256; do
  if (( s < 48 )); then v=small; else v=standard; fi
  rsvg-convert -w $s -h $s -o "$O/icon-kirios-$s.png" "$B/kirios-tile-$v.svg"
  rsvg-convert -w $s -h $s -o "$O/icon-update-$s.png" pkgs/kiri-update/org.kirios.Update-$v.svg
done
# icon sheet: every size on light and dark ground
{
  echo '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1000" height="420">'
  echo '<rect width="1000" height="210" fill="#EEF1F4"/><rect y="210" width="1000" height="210" fill="#1B1E26"/>'
  for row in 0 1; do x=10
    for s in 16 24 32 48 64 128; do
      if (( s < 48 )); then v=small; else v=standard; fi
      for icon in "$B/kirios-tile-$v.svg" "pkgs/kiri-update/org.kirios.Update-$v.svg"; do
        cp "$icon" "$T/"
        echo "<image x=\"$x\" y=\"$((row*210+40))\" width=\"$s\" height=\"$s\" xlink:href=\"${icon##*/}\"/>"
        x=$((x+s+12))
      done
    done
  done
  echo '</svg>'
} > "$T/icons.svg"
rsvg-convert -o "$O/icon-sheet.png" "$T/icons.svg"
# wallpapers
for w in wallpaper lagoon sunset tiare night maunga; do
  rsvg-convert -w 1920 -h 1080 -o "$O/wallpaper-$w-1920.png" "$B/kirios-$w.svg"
done
# header lockup (96 px = 48 px at 2x) on the night header
rsvg-convert -h 96 -o "$O/lockup-96.png" "$B/kirios-logo-horizontal.svg"
rsvg-convert -w 600 -b '#F6EFE3' -o "$O/wordmark-light.png" "$B/kirios-wordmark-light.svg"
rsvg-convert -w 600 -b '#FFFFFF' -o "$O/wordmark-mono.png" "$B/kirios-icon-mono.svg"
cp "$B/plymouth-background.svg" "$T/bg.svg"
# Plymouth: frames at 0, 25, 50, 75 % of the loop on the background, 1920x1080
n=72
for i in 0 18 36 54; do
  read -r fx fw < <(awk -v i=$i -v n=$n 'function ease(u){return u<0?0:(u>1?1:(u<0.5?2*u*u:1-2*(1-u)*(1-u)))}
    BEGIN{t=i/n; x0=60; w=180; if(t<0.6){s=0;e=ease(t/0.6)}else{s=ease((t-0.6)/0.4);e=1}
    printf "%.2f %.2f\n", x0+s*w, (e-s)*w}')
  sed -e "s/@FX@/$fx/" -e "s/@FW@/$fw/" "$B/plymouth-frame.svg" > "$T/f.svg"
  rsvg-convert -o "$T/f.png" "$T/f.svg"
  cat > "$T/ply.svg" <<SVG
<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1920" height="1080">
<image width="1920" height="1080" preserveAspectRatio="none" xlink:href="bg.svg"/>
<image x="$(( (1920-390)/2 ))" y="$(( 1080*45/100 - 78 ))" width="390" height="156" xlink:href="f.png"/>
</svg>
SVG
  rsvg-convert -o "$O/plymouth-frame-$i-1920.png" "$T/ply.svg"
done
# Calamares: sidebar logo at its real 80x80 on night; welcome banner; syslinux
rsvg-convert -w 80 -h 80 -b '#0A0C12' -o "$O/calamares-sidebar-80.png" "$C/kirios-sidebar.svg"
rsvg-convert -w 660 -h 200 -o "$O/calamares-welcome.png" "$C/kirios-welcome.svg"
rsvg-convert -w 640 -h 480 -b '#0A0C12' -o "$O/syslinux-splash.png" iso/kiri-desktop/syslinux/splash.svg
echo done
