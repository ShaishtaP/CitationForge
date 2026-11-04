# Deploying CitationForge for free

Every service below has a free tier that needs **no credit card**. If a signup ever asks for one, stop and use a different option.

Do the steps in order: the database first, then the API, then the website, then connect them.

## 1. MongoDB Atlas (database)

1. Go to https://www.mongodb.com/cloud/atlas/register and sign up (Google or GitHub login is fine).
2. Create a cluster and pick **M0 (Free)**. Provider: AWS. Region: the one closest to you (e.g. Mumbai).
3. **Database user**: create a username and password. Save the password somewhere safe; you'll need it in step 5.
4. **Network Access**: add the IP address `0.0.0.0/0` ("allow access from anywhere").
   Render's free servers don't have a fixed IP, so this is needed. The database is still protected by the username and password.
5. Click **Connect → Drivers** and copy the connection string. Replace `<db_password>` with your password.
6. Paste it as `MONGODB_URI=...` into **both** `server/.env` and `retrieval/.env` (never into a file that gets committed).
7. Restart the server. The website should now show **Database: connected**.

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
3. Open your Vercel URL. After the server wakes up, both pills should be green.

## Good to know

- **Auto-deploy**: every `git push` to `main` redeploys both Render and Vercel.
- **Sleeping server**: Render's free tier sleeps after about 15 minutes without visitors. The first visit afterwards takes up to a minute, and the page shows "Waking up the free server…".
- **`VITE_` variables are baked in at build time.** If you change `VITE_API_URL` in Vercel, redeploy the site.
- **Python service**: it will be deployed to Hugging Face Spaces once it does retrieval. It isn't needed for the live site yet.
