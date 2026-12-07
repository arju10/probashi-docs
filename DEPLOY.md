# Deploy Probashi Docs for free

"Deploy" means: put the app on the internet so other people can open it with a link.

**Read this first.** Free hosting has limits, and I have not been able to test any of these paths myself (no Docker or cloud account in my workspace). Where something is unverified, it says so. Free plans also change; the facts below were checked in November 2026.

## Why this is harder than a normal app

Most free hosts give a small amount of memory. This project runs **three** things:

| Piece | Where it can live for free |
| --- | --- |
| Database | **Supabase** free plan (500 MB, 2 projects; a project pauses after about a week without activity, and you can resume it from the dashboard) |
| Chat AI | **Groq** free key (has rate limits) |
| Backend + embedding service | needs a machine with **about 2 GB of free memory** (the embedding model alone uses roughly 1 GB) |

The last row is the hard part. Typical free web hosts (for example Render's free plan: sleeps after 15 minutes idle, 750 hours a month) are meant for one small app, and I could not confirm they have enough memory for the embedding service. So pick one of these three paths.

---

## Path A: your own Ubuntu computer + a free public link (easiest, good for a demo)

Cost: nothing. No credit card. The app is online only while your computer is on and running it.

1. Start the app as in `GUIDE.md` (`docker compose up -d`). Check <http://localhost:8000/app/> works.
2. Install Cloudflare's small tunnel program:

   ```bash
   sudo mkdir -p --mode=0755 /usr/share/keyrings
   curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg | sudo tee /usr/share/keyrings/cloudflare-main.gpg >/dev/null
   echo 'deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main' | sudo tee /etc/apt/sources.list.d/cloudflared.list
   sudo apt update && sudo apt install -y cloudflared
   ```

   (If these lines stop working, Cloudflare's install page has the current ones.)
3. Open the tunnel:

   ```bash
   cloudflared tunnel --url http://localhost:8000
   ```

4. It prints a link like `https://random-words.trycloudflare.com`. Add `/app/` to the end and share it.

Limits (from Cloudflare's own page): quick tunnels are "for testing and development only", have no uptime promise, and the link changes every time you restart. Good for showing your teacher or a client. Not for real use.

**Before sharing:** the demo accounts have public passwords (`admin12345`). Change them, or anyone with the link can sign in as the owner. Easiest: create your own user in the app and use Supabase (Path B step 1 and 2) with `RUN_SEED=false`, so the demo users are never created.

---

## Path B: always-on free server (Oracle Cloud Always Free) + Supabase + Groq

Cost: nothing, but Oracle asks for a **credit card to verify your identity**. Free accounts are not charged if you only use Always Free resources. Servers are sometimes "out of capacity" in a region, so you may need to retry later.

**Size check (important):** Oracle cut the free Ampere (ARM) server on 15 June 2026 from 4 CPUs / 24 GB to **2 CPUs / 12 GB**. That is still enough for this project (it needs about 2 GB). Do not use the tiny 1 GB "AMD micro" server: it is too small.

**Unverified risk:** Ampere servers are ARM computers. I could not confirm that the embedding image (`text-embeddings-inference:cpu-1.10`) has an ARM version. Test it on the server before you invest time:

```bash
docker manifest inspect ghcr.io/huggingface/text-embeddings-inference:cpu-1.10 | grep -i arm64
```

If nothing is printed, it has no ARM build. In that case the assistant's note search will not work on that server, and you should ask me for the alternative (a hosted embedding API).

### Steps

1. **Supabase (database).** Create a free project at <https://supabase.com>. Open **Connect**, choose **Session pooler**, and copy the connection string. Put your database password in it. See "Use Supabase for the database" in `README.md`.
2. **Groq key.** See step 3 of `GUIDE.md`.
3. **Create the server.** In Oracle Cloud: Compute, Create instance, image **Ubuntu**, shape **VM.Standard.A1.Flex** with 2 OCPU and 12 GB memory. Download the SSH key it offers. Note the public IP.
4. **Connect and install Docker:**

   ```bash
   chmod 600 ~/Downloads/ssh-key-*.key
   ssh -i ~/Downloads/ssh-key-*.key ubuntu@YOUR_SERVER_IP
   ```

   Then on the server, run the Docker install commands from step 2 of `GUIDE.md`.
5. **Copy the project to the server** (run this on your own computer, not the server):

   ```bash
   scp -i ~/Downloads/ssh-key-*.key ~/Downloads/probashi-docs.zip ubuntu@YOUR_SERVER_IP:~
   ```

   On the server: `sudo apt install -y unzip && unzip probashi-docs.zip && cd probashi-docs && cp .env.example .env`
6. **Fill in `.env`** on the server: `JWT_SECRET_KEY` (see step 4 of `GUIDE.md`), `LLM_API_KEY` (Groq) and `DATABASE_URL` (the Supabase session-pooler string). Use `nano .env`.
7. **Start it:**

   ```bash
   docker compose -f docker-compose.supabase.yml up -d --build
   docker compose -f docker-compose.supabase.yml logs -f backend
   ```

   The first start downloads the embedding model, so wait for the `ingested ... chunks` lines. The demo data is not created (`RUN_SEED=false`), so there are no users yet: create the first one with the **Register** call at `/docs` (see "API examples" in `README.md`). Public registration creates **staff**, so promote your own account to admin once, in the Supabase **SQL editor**: `update users set role = 'admin' where email = 'you@example.com';`
8. **Let people reach it.** Two things block port 8000 by default:
   - Oracle's firewall: in the instance's VCN, add an **ingress rule** for TCP port 8000.
   - Ubuntu's own rules on Oracle images: `sudo iptables -I INPUT -p tcp --dport 8000 -j ACCEPT`

   Then open `http://YOUR_SERVER_IP:8000/app/`.
9. **HTTPS (recommended).** Plain `http` sends passwords unencrypted. The simplest free fix is the Cloudflare tunnel from Path A, run on the server, so people use the `https://...trycloudflare.com` link instead of the IP. For a permanent link you need a free Cloudflare account and your own domain name; that is outside this guide.

---

## Path C: Render (web host) + Supabase + Groq

Render's free web service can build from this project's `Dockerfile`, but:

- it sleeps after 15 minutes idle (about a minute to wake up),
- I could not confirm its memory is enough, and it cannot run the embedding service as well,
- so the assistant's note search would need a hosted embedding service instead. The code currently expects the embedding service in `EMBEDDING_BASE_URL` and a 384-number vector size, so switching providers means a code change and a new database migration.

I do not recommend this path until that change is made. If you want it, tell me and I will do the change; chat questions about workers and documents would work either way, only the "notes" search depends on embeddings.

---

## Which one should I choose?

| Goal | Choose |
| --- | --- |
| Show it to a teacher or friend this week | **Path A** |
| A link that is online all the time | **Path B** (check the ARM point first) |
| Only a basic free web host, no card | Path C (needs a code change first) |

## Free-plan reminders

- Supabase pauses an unused project after about a week. Open the dashboard and click **Restore**, or open the app at least once a week.
- Groq's free key has rate limits. When it runs out the chat says "The free AI quota is used up for now."
- Never put real worker data on a free service without reading the privacy note in `README.md`.
- Never share your `.env` file or post keys in screenshots.
