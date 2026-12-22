# Cobble Mobile App — development branch

This is a development candidate, not a released installer.

- Native Android chat with pinned HTTPS, Android Keystore signing, explicit physical one-time pairing and durable replay protection. Use your trusted private LAN or approved VPN; never expose the chat or RDP port to the public internet.
- Original Cobble conversations, scoped projects, attachments and normal work approval paths remain on the desktop. Reconnecting does not require repeating pairing. Locally disable/revoke a lost phone; existing owner conversation records remain.
- The production embedded viewer uses pinned FreeRDP Android source, not the external Microsoft app. Connect with ordinary Windows credentials and verify the server certificate; normal Windows RDP/NLA and TLS apply. Touch/mouse and explicit popup keyboard show/hide are part of the viewer. The development-only bare companion has an external Windows App fallback, not the embedded release candidate.
- A foreground viewer lease rechecks signed paired authorization; revocation, expiry or connection loss closes the app's viewer. This does not revoke standalone Windows account credentials or log off the Windows session. Standard Windows Remote Desktop on supported Pro/Enterprise/Education editions must be enabled by the owner on a trusted network; Windows Home cannot host Microsoft's built-in RDP. RDP can lock the local physical console and is not necessarily Steam Link-style same-console sharing. Elevation keeps normal Windows authentication and UAC prompts; no bypass. No Windows password is sent to chat; normal RDP bookmark credential handling is separate.
- Owned xrdp/TLS emulator tests have proved actual screen display, pointer/key input, popup keyboard show/hide and reconnect. The Windows secure-desktop/UAC behavior, physical phone, and owner's Windows edition/network still require verification. This new lease is under test, not proven by those earlier viewer gates.
- No installer release until the combined acceptance gates pass.

Official references: https://learn.microsoft.com/en-us/windows-server/remote/remote-desktop-services/remotepc/remote-desktop-allow-access ; https://developer.android.com/reference/android/security/keystore/KeyGenParameterSpec.html .
