set +e
p=$(hold_session student); q=$(hold_session testu)
sess_info
for u in kiri-update-check.service kiri-update-install.service kiri-update-check@metered.service kiri-update-install@unprotected.service kiri-update-restore.service; do
  echo "$u start: student=$(pk student $p org.freedesktop.systemd1.manage-units $u start) testu=$(pk testu $q org.freedesktop.systemd1.manage-units $u start)"
done
for a in undo set set-protected set-connection-cost usb-import; do echo "$a: student=$(pk student $p org.kirios.update.$a) testu=$(pk testu $q org.kirios.update.$a)"; done
as_user student 'loginctl show-session "$XDG_SESSION_ID" -p Seat -p Active -p Class; busctl call org.freedesktop.systemd1 /org/freedesktop/systemd1 org.freedesktop.systemd1.Manager StartUnit ss kiri-update-install.service replace; echo rc=$?'
sess_info
