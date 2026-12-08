FROM node:22.12.0-alpine

WORKDIR /app
COPY frontend/ ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi

EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

