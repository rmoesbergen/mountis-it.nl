FROM nginxinc/nginx-unprivileged:stable-alpine

COPY --chown=nginx:nginx site/ /usr/share/nginx/html/
COPY deploy/default.conf /etc/nginx/conf.d/default.conf