# HTTP X-Ray
[![Docker Build](https://github.com/djsik1/http-xray/actions/workflows/docker-build.yml/badge.svg)](https://github.com/djsik1/http-xray/actions/workflows/docker-build.yml)

A "day in the life of a request" classroom demo for CompTIA Tech+/A+. Type a
URL, watch it animate live through a real DNS lookup, TCP handshake,
optional TLS handshake, and raw HTTP request/response — with real timings
and the literal bytes sent over the wire.

## Run it before class

**With Docker (recommended):**
```
docker compose up -d --build
```
Then open **http://localhost:5000** (or `http://<host-ip>:5000` if running
on a remote machine).

**Without Docker:**
```
pip install -r requirements.txt
python app.py
```

Then open **http://127.0.0.1:5000** in a browser (dark, high-contrast
retro-terminal theme — works well shared over a screen share).

## Try in class

- `http://example.com` — simplest case, no TLS stage
- `https://en.wikipedia.org` — shows the TLS handshake stage with real cipher info
- `http://this-does-not-exist.invalid` — shows the DNS stage failing (good troubleshooting moment)

## Notes

- Requires internet access on the machine running it — it makes real outbound requests.
- Uses a short artificial pause between stages purely so the animation is
  readable on a fast connection; the timing numbers shown are real,
  measured from the actual network calls.
- No dependencies beyond Flask — everything else (DNS/TCP/TLS/HTTP) uses
  Python's standard library `socket`/`ssl` so the raw request/response text
  can be shown verbatim.
- The header skull is real ASCII art, not original work — "Skull" by
  Veronica Karlsson, via [asciiart.eu](https://www.asciiart.eu/mythology/skeletons),
  used here under that site's copy-and-paste-friendly gallery norms. Keep
  the credit if this project gets shared or handed to students.

## License

[MIT](LICENSE) — free to use, modify, and share, including for your own
classroom.
