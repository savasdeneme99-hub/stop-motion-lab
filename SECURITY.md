# Security and privacy

Run the panel on a trusted Mac. Keep it on loopback. Do not expose the port through a proxy or tunnel. Local processes may access the panel.

- Projects, cached results and audio are stored under Projects on new installations. Use STOP_MOTION_DATA to select a private directory outside your checkout. Treat backups and logs as sensitive.
- Codex receives prompts, scene information and reference images for generation. AI33 receives text and voice settings when selected. Whisper alignment and optional tracking run locally after model downloads.
- Never submit keys, project archives or unredacted logs. Revoke exposed keys with their provider. Use GitHub private vulnerability reporting when available. Otherwise request a private contact channel without sharing exploit details publicly.
