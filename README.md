# Mountis IT static site

This is a static copy of the published Mountis IT pages in `site/`. It has no WordPress, server-side code, build step, or runtime dependencies. Page URLs map to their local directory `index.html`; site styles and the mobile navigation script are in `site/assets/`, and downloaded media and legal PDFs are in `site/assets/media/`.

The `deploy/Dockerfile` packages `site/` in the standard `nginx:alpine` image, installs `deploy/nginx.conf` and `deploy/default.conf`, prepares writable cache directories, and runs Nginx as the unprivileged `nginx` user. The container listens on port `8080`, uses the custom 404 page, and disables Nginx version tokens. Build it locally from the repository root with:

```sh
docker build -f deploy/Dockerfile -t mountis-it .
```

The `Build and publish Docker image` workflow publishes the image to `ghcr.io/<owner>/<repository>` on pushes, using branch, tag, and commit-SHA tags; the default branch also receives `latest`. It uses the repository's `GITHUB_TOKEN` and requires the workflow to have package write permission.

For a non-container Nginx setup, point the document root at the `site/` directory and enable directory indexes. For example:

```nginx
server {
    listen 80;
    server_name mountis-it.nl www.mountis-it.nl;
    root /srv/www/mountis-it.nl/site;
    index index.html;
    server_tokens off;

    location / {
        try_files $uri $uri/ =404;
    }

    error_page 404 /404.html;
}
```

The static SEO files are `robots.txt` and `sitemap.xml`.

## Tests

Run `python3 -B -m unittest discover -s tests -v` to check that local page, asset, CSS, sitemap, and fragment references under `site/` resolve and that JavaScript files have valid syntax. The test command requires Python 3 and Node.js; GitHub Actions runs it on pushes and pull requests. Third-party URLs are not fetched so the checks remain deterministic.