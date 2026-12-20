# Windows portable usage

Extract the complete portable ZIP into a local folder and run MediaTrackForge.exe,
or run the separate onefile executable. No Python installation or administrator
privileges are required for ordinary application use. The executable is unsigned;
Windows SmartScreen/antivirus reputation and consumer Windows acceptance are not
established by CI. Do not ignore security warnings merely to run an unknown file.

The anvil identifies the application. The upper right shows the version, Packaged,
the short checkout revision and whether the builder had local changes. If source
information is unavailable, the header shows “source unknown”. Technical result
details include a short source fingerprint. After an FFmpeg failure, **Copy
diagnostics** includes the same identification. Share that report instead of a
screenshot containing media names or paths. Use the supplied checksums to verify
downloads. A matching version or fingerprint alone cannot authenticate a build.

FFmpeg and ffprobe are required external native tools on PATH. The application
checks versions and baseline file/MKV/MP4 capabilities locally, without internet.
Operation-specific subtitle encoders and extraction filters are checked separately.
It does not require the latest release. One independently verified Windows option is:

```powershell
winget install --id Gyan.FFmpeg --exact
```

Review that package yourself and restart the application after PATH changes.
The application never executes winget, installs media tools or checks online for
updates automatically. FFmpeg licensing depends on the chosen external build;
neither FFmpeg nor ffprobe is redistributed in these application artifacts.

Read-only trusted Windows share inputs remain supported; output must be on a supported
local volume. Sources are preserved, existing output is never overwritten, and only
independently validated staged output is published. Review every warning before the
explicit execution decision. Unverified cleanup requires retaining recovery evidence.

External SRT accepts strict UTF-8 and BOM-declared UTF-16 LE/BE. Other supported
legacy input requires an explicit Windows-1252 or ISO-8859-1 choice with a bounded
preview. Encoding is separate from language metadata. Originals remain read-only;
UTF-8 normalization occurs only in owned staging. Changing an imported subtitle's
encoding requires renewed review. Invalid encodings, cues and limits fail safely.

Onefile temporarily extracts its bundled runtime using PyInstaller's standard mechanism;
allow it to finish safe shutdown. Onedir keeps that runtime beside the executable and
must be moved as a complete folder. No installer, background update service, telemetry
or credentials store is introduced. To remove an idle portable copy, delete only its
application files; keep media and any required recovery evidence.

LICENSE.txt covers application-owned code. THIRD_PARTY_NOTICES.txt contains the actual
build's redistributed notices; THIRD_PARTY_COMPONENTS.json identifies components and
runtime files. Keep those companions with the onefile download. The executable also
embeds them. CI artifacts are tested review builds, not owner-authorized Releases.
