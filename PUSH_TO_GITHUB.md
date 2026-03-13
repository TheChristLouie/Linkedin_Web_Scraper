# Push to GitHub

The repo is initialized with one commit. To push to GitHub:

1. **Create a new repository on GitHub**
   - Go to https://github.com/new
   - Repository name: `linkedin-job-scraper` (or any name you like)
   - Leave it empty (no README, .gitignore, or license)
   - Click Create repository

2. **Add the remote and push** (replace `YOUR_USERNAME` with your GitHub username):

   ```bash
   cd "c:\Users\chris\OneDrive\Desktop\linkedin-job-scraper"
   git remote add origin https://github.com/YOUR_USERNAME/linkedin-job-scraper.git
   git branch -M main
   git push -u origin main
   ```

   If you use SSH:
   ```bash
   git remote add origin git@github.com:YOUR_USERNAME/linkedin-job-scraper.git
   git branch -M main
   git push -u origin main
   ```

Done. Your scraper code will be on GitHub.
