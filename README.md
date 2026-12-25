<div align="center">

# Hi, I'm Ali Nekoee Rad 👋

### AI & Full-Stack Software Engineer · LLM Applications, RAG & Backend Systems

*Building resilient backend infrastructure and agentic AI systems.*

[![Website](https://img.shields.io/badge/Website-alinr2002.ir-0f172a?style=flat-square&logo=google-chrome&logoColor=white)](https://alinr2002.ir)
[![GitHub](https://img.shields.io/badge/GitHub-alinekoeerad-181717?style=flat-square&logo=github&logoColor=white)](https://github.com/alinekoeerad)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-Connect-0A66C2?style=flat-square&logo=linkedin&logoColor=white)](https://linkedin.com/in/YOUR_LINKEDIN)
[![Email](https://img.shields.io/badge/Email-Contact_Me-EA4335?style=flat-square&logo=gmail&logoColor=white)](mailto:YOUR_EMAIL@example.com)

</div>

---

### About Me

- 🎓 **M.Sc. Student in Software Engineering** at Kharazmi University, Tehran *(2026 – Present)* · **B.Sc. in Computer Engineering**, University of Zanjan *(2020 – 2025)*.
- 🧠 Focused on **LLM Applications, Multimodal & Hybrid RAG, Agentic AI**, and **resilient Backend / Full-Stack engineering**.
- 💼 **Freelance Full-Stack Developer** delivering end-to-end commercial systems (including `vakilkianersi.ir` and custom e-commerce platforms), and former **Software Engineering Intern at Iran Khodro (IKCO)**.
- 🏆 Completed the 31-day intensive **Quera LLM Applications** engineering program with a **full score (2026)**.
- 🌐 My portfolio, engineering notes, and interactive terminal live at **[alinr2002.ir](https://alinr2002.ir)** — self-hosted on my own **Personal Tech Hub**.

---

### Featured Projects

#### 🤖 [DevTwitter AI](https://github.com/alinekoeerad) · *Bilingual Multimodal RAG Knowledge Assistant*
A Persian/English RAG assistant over a 6-year archive (~10,050 posts & 4,298 extracted web links) of the `@DevTwitter` Telegram channel with strict source grounding.
- **Architecture:** Local zero-cost Hybrid Search (`multilingual-e5-large` Dense + Persian-normalized `BM25` Sparse with RRF fusion), intent routing, abstention gating, and a **Streaming Citation State Machine** to validate `[Post #ID]` references over SSE in real time.
- **Production & Delivery:** Offline GPU backfill pipeline (`faster-whisper` / `Qwen2.5-VL-7B`), SSRF protection, BYOK support, Next.js 15 RTL web app + `aiogram v3` Telegram bot, containerized with Docker Compose, 38 `pytest` tests & CI.
- **Stack:** `Python` `FastAPI` `Qdrant` `fastembed` `SQLite (WAL)` `Gemini / Groq / OpenRouter` `Next.js 15` `aiogram v3` `Docker`

#### 🛠️ [Personal Tech Hub](https://github.com/alinekoeerad) · *Self-Hosted Modular Control Plane & Portfolio*
A modular self-hosted platform powering **[alinr2002.ir](https://alinr2002.ir)** that unifies portfolio CMS, project hosting, file server, infrastructure monitoring, and granular access control.
- **Security & Infra:** Multi-layer auth with `TOTP 2FA`, recovery codes, temporary pass links (`/pass/[token]`), quotas, rate limiting, audit logs, isolated Docker networks (`edge-net` / `internal-net` / `apps-net`), `docker-socket-proxy`, and automated S3 offsite backups.
- **Capabilities:** Dual deployment modes (Traefik v3 + Compose or All-in-One Caddy container), bilingual CMS with GitHub README/Mermaid rendering, PDF resume builder, and full observability stack.
- **Stack:** `Go 1.26` `Next.js 15` `React 19` `TypeScript` `PostgreSQL 16` `Redis 7` `MinIO` `Traefik v3` `Prometheus` `Grafana`

#### 🍯 [Baba Khorram Honey](https://github.com/alinekoeerad) · *Custom E-Commerce & Headless CMS*
A custom RTL e-commerce platform and CMS built for direct organic honey sales, eliminating heavy storefront dependencies and streamlining local messaging/ordering flows.
- **Engineering:** Server-side cart & price re-validation, `AES-256-GCM` encrypted invoice sharing links, custom CMS with PostgreSQL/Prisma + offline mock fallback, media reference tracking, and `Sharp` image optimization.
- **Security & QA:** `Better Auth` with `Argon2id` hashing, audit logging, rate-limited search, 29 `Vitest` unit suites, DB integration tests, and 8 `Playwright` E2E scenarios.
- **Stack:** `Next.js 16` `React 19` `TypeScript` `Tailwind CSS v4` `PostgreSQL` `Prisma 7` `Better Auth` `Docker` `Vitest` `Playwright`

#### 🚗 [Self-Driving RC Car](https://github.com/alinekoeerad) · *Autonomous Exploration & Topological Mapping*
B.Sc. thesis project implementing an autonomous robot that explores unknown environments, builds topological maps, and navigates using visual **ArUco** markers as "virtual GPS" to eliminate odometry drift.
- **Core Systems:** Wavefront Frontier Detection (WFD) + `A*` pathfinding over `NetworkX` graphs, sub-pixel ArUco localization & perspective transformation (`OpenCV`), and a 3-tier real-time architecture (ESP32-CAM + ESP32 Wi-Fi failsafe controller + Python server + C#/.NET 8 WPF MVVM dashboard over TCP).
- **Stack:** `Python` `OpenCV` `NetworkX` `Flask` `C# / .NET 8 (WPF)` `ESP32 (C++/Arduino)`

#### 🏋️ [Smart Coach (`my-workout-app`)](https://github.com/alinekoeerad/my-workout-app) · *Offline-First AI Workout PWA* · [**Live Demo ↗**](https://alinekoeerad.github.io/my-workout-app/)
A zero-framework Progressive Web App for strength training, progressive overload tracking, and AI-assisted coaching built to work 100% offline inside the gym.
- **Highlights:** Multi-strategy Service Worker caching (*Network-First*, *Cache-First*, *Stale-While-Revalidate*), superset/circuit engine with biomechanical **Smart Swap**, 12-week streak heatmap & 1RM analytics, Gemini AI coach, and serverless cloud sync via Google Apps Script.
- **Stack:** `Vanilla JS` `HTML5 / CSS3` `PWA / Service Worker` `Gemini API` `Google Apps Script` `GitHub Actions`

#### 📚 [LLM Apps Course & LibreChat RAG](https://github.com/alinekoeerad) · *Applied LLM Engineering*
40+ hands-on notebooks covering prompt engineering, LCEL, CoT, CAG vs. RAG, and quantitative evaluation with `RAGAS` — culminating in **LibreChat**, a bilingual hybrid RAG pipeline with automatic Persian-to-English query translation, `FlashRank` language-aware reranking, and strict `Pydantic` structured outputs.
- **Stack:** `Python` `LangChain (LCEL)` `Gemini API` `ChromaDB` `BM25` `FlashRank` `RAGAS` `Pydantic` `LangSmith`

---

### From The Garage *(Systems & Hardware Builds)*

- **32-bit Pipelined RISC CPU (Logisim):** Designed from scratch with custom ALU, 32-bit Register File (`R0 = 0`), Hazard Detection, and Data Forwarding.
- **OpenCore Hackintosh (Acer Nitro 5):** Custom OpenCore EFI with hand-crafted ACPI patches, Intel UHD acceleration, dGPU disabling, and native audio/Wi-Fi.

*Read full write-ups at [alinr2002.ir](https://alinr2002.ir).*

---

### Tech Stack

| Domain | Technologies |
| :--- | :--- |
| **AI, LLMs & Vision** | `LangChain (LCEL)` · `Qdrant` · `ChromaDB` · `fastembed` · `BM25` · `FlashRank` · `RAGAS` · `Gemini API` · `OpenCV` · `ArUco` |
| **Backend & Systems** | `Python` · `FastAPI` · `Django` · `Go` · `C# / .NET (WPF)` · `REST APIs` · `ESP32 (C/C++)` |
| **Frontend & Mobile** | `Next.js` · `React` · `TypeScript` · `Tailwind CSS` · `Vanilla JS / PWA` · `Flutter & Dart` |
| **Data & Storage** | `PostgreSQL` · `Prisma` · `Redis` · `SQLite` · `MinIO (S3)` · `MySQL` · `SQL Server` |
| **DevOps & Observability** | `Docker / Compose` · `Traefik v3` · `Caddy` · `Linux` · `GitHub Actions` · `Prometheus` · `Grafana` |

---

<div align="center">

![Ali's GitHub Stats](https://github-readme-stats.vercel.app/api?username=alinekoeerad&show_icons=true&theme=tokyonight&hide_border=true)
![Top Languages](https://github-readme-stats.vercel.app/api/top-langs/?username=alinekoeerad&layout=compact&theme=tokyonight&hide_border=true)

</div>
