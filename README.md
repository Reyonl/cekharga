# CekHarga.id - Affiliate Revenue Project

Proyek affiliate + video pendek faceless untuk Shopee & TikTok Shop.

## Folder Structure
```
cekharga/
├── data/                  # Data produk & link affiliate
│   └── products.json      # Sumber utama produk (JSON)
├── site/                  # Landing page statis (Vercel)
│   ├── index.html
│   └── styles.css
├── scripts/               # Pipeline automation
│   ├── fetch_products.py  # Fetch produk dari Shopee (jika perlu)
│   ├── generate_video.py  # Generate video dari data produk
│   └── render_videos.py   # Render video MP4 pakai ffmpeg
├── assets/                # Font, icon, logo
├── output/                # Hasil video
│   ├── videos/            # Video MP4 siap upload
│   └── scripts/           # Script video (teks hook/CTA)
└── config.json            # Konfigurasi umum
```

## Setup Awal
1. Deploy `site/` ke Vercel atau Netlify
2. Edit `data/products.json` dengan link affiliate
3. Jalankan pipeline: `python scripts/generate_video.py && python scripts/render_videos.py`
4. Upload hasil dari `output/videos/`

## Cron Schedule
- 07:00 — Laporan trending + link baru
- 10:00 — Reminder generate video batch
- 19:00 — Laporan performa hari ini
