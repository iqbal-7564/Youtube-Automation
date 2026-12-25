# Original V3.1 benchmark (offline)
This is an archive of the earlier topic-specific procedural 3D engine and its original generated synthetic narration. The V4 entrypoint does not call it or any previous cloud pipeline.
From this folder, with Python, FFmpeg, Blender, Pillow, NumPy, and fonts installed:
```sh
python -m vm_v3.documentary --plates output/plates --render-plates --narration documentary-narration.wav --output output/quantum-documentary.mp4
```
The result uses six original procedural Blender plates, animated crops and scientific overlays. It is CGI, not actual microscopy. The original narration was generated with a previous hosted service and is supplied as a local file; using it in this command does not call that service. Legacy online selection and publishing are not included in V4.
