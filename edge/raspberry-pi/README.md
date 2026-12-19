# Raspberry Pi field node

Two programs. Run either or both.

| File | Does |
| --- | --- |
| `agrisense_node.py` | reads soil (ADS1115), DHT22, flame sensor; posts to the API; switches the pump relay from the reply |
| `vision_node.py` | camera: counts animals and birds, recognises the owner's face, detects fire colour; posts events |

## Try it with no hardware
```bash
cp .env.example .env        # fill AGRISENSE_URL and AGRISENSE_KEY (register a node on the Admin page)
python3 agrisense_node.py --simulate --once
python3 vision_node.py --image some_photo.jpg --dry-run
```

## Real hardware
```bash
pip install -r requirements.txt
python3 agrisense_node.py
```
Wiring: `../../docs/HARDWARE.md`. To start on boot copy the two `.service` files to `/etc/systemd/system/` and run `sudo systemctl enable --now agrisense-node`.

Model files for the camera (`deploy.prototxt`, `mobilenet_iter_73000.caffemodel`, `face_model.yml`) are your own files from the original scripts; copy them next to `vision_node.py`. Without them it skips that detector and still does fire.
