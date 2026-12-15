FROM python@sha256:4a68d3169325c47e1bafbb86425220f03fbdff6f079a419e8d39407183288217
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && python -m pip install --no-cache-dir --only-binary=:all: Pillow==11.3.0
WORKDIR /opt/proof
COPY chain_flux.py checkpoint_store.py storyboard_timing.py storyboard_unified_demo.json flux-fp16-image-to-image.json ./
COPY tools/verify_recursive_preview.py tools/
COPY samples/seed1.png samples/
USER 65534:65534
