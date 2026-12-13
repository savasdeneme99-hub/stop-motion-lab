# Your first stop-motion clip

Follow the [macOS installation guide](../README.md#run-on-macos) and launch the studio. For a first test, start with a single subject and a fixed camera.

## Create a silent shot

1. Open **Prompt to Clip**. Paste the example below into **Scene description**.
2. Choose **Custom duration**, enter 2 seconds and select 6 poses per second. This produces 12 timeline positions. Adaptive generation can reuse poses.
3. Enable **Review key poses first** and select **Generate clip**. Check the face, scarf and background before approving the in-betweens.
4. Open **Frame check** after export. Select a flagged pose to inspect it. Use **Onion skin** to compare adjacent poses. Fast movement can trigger a warning even when a sequence looks right.
5. Use **Download MP4** to save the result. Find the project again under **Projects**.

> A small felt fox with a teal scarf takes two steps across fresh snow. The camera stays fixed at eye level. Warm light from a cabin falls across the snow. The fox keeps its mouth closed.

## Add narration

Run `bash setup.sh --full` before using **Script to Video**. Restart the studio, choose a voice source and match **Audio language** to the script. English is the default. Turkish and Spanish are also available.

Paste the script, then select **Create scene cards**. Edit the shot descriptions while keeping the spoken text intact. Leave the speaking character blank for voice-over. Choose **Generate all** when the cards are ready.

## Review a correction

Choose **Fix pose**, describe a single change and generate an alternative. Compare the original and replacement before accepting. Generating alternatives consumes image requests.

See [security and privacy](../SECURITY.md) before uploading private references or connecting a voice service.
