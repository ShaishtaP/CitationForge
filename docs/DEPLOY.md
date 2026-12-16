# Deploying CitationForge for free

Every service below has a free tier that needs **no credit card**. If a signup ever asks for one, stop and use a different option.

Do the steps in order: the database first, then the API, then the website, then connect them, then the Python service.

## 1. MongoDB Atlas (database)

1. Go to https://www.mongodb.com/cloud/atlas/register and sign up (Google or GitHub login is fine).
2. Create a cluster and pick **M0 (Free)**. Provider: AWS. Region: the one closest to you (e.g. Mumbai).
3. **Database user**: create a username and password. Save the password somewhere safe; you'll need it in step 5.
4. **Network Access**: add the IP address `0.0.0.0/0` ("allow access from anywhere").
   Render's free servers don't have a fixed IP, so this is needed. The database is still protected by the username and password.
5. Click **Connect → Drivers** and copy the connection string. Replace `<db_password>` with your password.
6. Paste it as `MONGODB_URI=...` into **both** `server/.env` and `retrieval/.env` (never into a file that gets committed).
7. Restart the server. Open http://localhost:5000/api/health: it should say `"database":"connected"`.

## 2. Render (Express API)

1. Go to https://render.com and sign up with GitHub.
2. **New → Web Service**, then connect the `CitationForge` repository (allow Render to access it).
3. Fill in:

   | Setting           | Value              |
   | ----------------- | ------------------ |
   | Name              | `citationforge-api` (or anything) |
   | Branch            | `main`             |
   | Root Directory    | `server`           |
   | Language          | Node               |
   | Build Command     | `npm ci`           |
   | Start Command     | `npm start`        |
   | Instance Type     | **Free**           |

4. **Environment variables**:
   - `MONGODB_URI` = your Atlas connection string
   - `CLIENT_ORIGIN` = `http://localhost:5173` for now (we change it in step 4)
   - `NODE_ENV` = `production`. Without it, the server can't tell visitors apart (they would all share one question limit), and anyone could save evaluation runs.
5. Under **Advanced**, set **Health Check Path** to `/api/health`.
6. Click **Create Web Service** and wait until it says **Live**.
7. Open `https://<your-service>.onrender.com/api/health`. You should see `"status":"ok"`.

## 3. Vercel (React website)

1. Go to https://vercel.com and sign up with GitHub (the **Hobby** plan is free).
2. **Add New → Project**, then import `CitationForge`.
3. Set **Root Directory** to `client`. Vercel detects **Vite** on its own.
4. Add the environment variable `VITE_API_URL` = `https://<your-service>.onrender.com` (no `/api` at the end).
5. Click **Deploy**. You get a URL like `https://citationforge-xyz.vercel.app`.

## 4. Connect the website and the API

1. In Render, open your service, go to **Environment**, and set `CLIENT_ORIGIN` to your Vercel URL.
2. Save. Render redeploys by itself.
3. Open your Vercel URL. After the server wakes up, the line under the tabs should stop saying it can't reach the server. (It only says **Ready** after step 5.)

## Good to know

- **Auto-deploy**: every `git push` to `main` redeploys the Render services and Vercel.
- **Sleeping server**: Render's free tier sleeps after about 15 minutes without visitors. The first visit afterwards takes up to a minute, and the page shows "Waking up the free server…".
- **`VITE_` variables are baked in at build time.** If you change `VITE_API_URL` in Vercel, redeploy the site.
- **Python service**: it is the second Render service (step 5) and sleeps the same way. The first question after a quiet spell wakes both services, so it can take a minute or two.
- **Free hours**: Render gives 750 free hours a month, shared by all your free services. Sleeping services don't use them, so a demo stays well under.

## 5. Render again (Python retrieval service)

The Python service (search, embeddings, answers) runs as a **second free Render web service**, built from [`retrieval/Dockerfile`](../retrieval/Dockerfile). (Hugging Face Spaces was the first plan, but in December 2026 its Docker Spaces needed a paid plan.)

Will it fit? A free Render service has 512 MB of memory. Measured on the laptop on 16 Dec, the service used about 290 MB with the model and both manuals loaded.

**a. Make a shared password.** Anyone on the internet can reach the Python service's address, so it only answers requests that carry a secret key (otherwise anyone could use up your Groq quota). In a terminal, run:

```powershell
py -c "import secrets; print(secrets.token_urlsafe(32))"
```

Keep the printed value handy for steps b and c. It's a password: don't commit it or paste it into chat.

**b. Create the service.** In Render: **New → Web Service**, pick the same `CitationForge` repository, and fill in:

| Setting           | Value              |
| ----------------- | ------------------ |
| Name              | `citationforge-retrieval` |
| Branch            | `main`             |
| Region            | the same as the first service (e.g. Singapore) |
| Root Directory    | `retrieval`        |
| Language          | **Docker**         |
| Instance Type     | **Free**           |

Dockerfile path and build context can stay as Render fills them in (`./Dockerfile` and `.` inside `retrieval`).

**Environment variables** (type them in, don't use "Add from .env"):
- `MONGODB_URI` = the same Atlas string as the first service
- `GROQ_API_KEY` = your Groq key
- `RETRIEVAL_API_KEY` = the value from step a

Under **Advanced**, set **Health Check Path** to `/health`. Click **Create Web Service**. The first build downloads packages and the model (about 5 to 10 minutes), then it says **Live**.

Open `https://citationforge-retrieval.onrender.com/health` (Render shows the exact address at the top of the service). You should see `"database":"connected"`, `"embedder":"bge-small-en-v1.5"` and `"search":"ready"`.

**c. Point the first service at it.** In Render, open the **Express** service → **Environment**, and add:
- `RETRIEVAL_URL` = the Python service's address from step b (no `/` at the end)
- `RETRIEVAL_API_KEY` = the value from step a

Render redeploys. Now the live site can answer questions, and its status line should say **Ready**. The two manuals are already in your Atlas database, so there is nothing to upload.

## 6. Check the live site

Open your Vercel URL and check:

1. The status line reaches **Ready**. Note how long it takes: the first visit wakes both Render services, so a minute or two is normal.
2. Click the example question about verification and validation. You should get an answer with page citations.
3. Click the cyber insurance example. It should say **Not answered**.
4. Open the **Evaluation** tab. The test results should be there.

