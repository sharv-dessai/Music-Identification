# Multi-stage Dockerfile for React Frontend
# Stage 1: Build the production bundle with Node.js
FROM node:20-alpine AS builder

WORKDIR /app

# Install dependencies using clean install
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install

# Copy application source and build production artifacts
COPY frontend/ ./
RUN npm run build

# Stage 2: Serve the production build using Nginx on port 3000
FROM nginx:alpine

# Remove default Nginx config and copy custom reverse-proxy config
RUN rm -rf /etc/nginx/conf.d/*
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf

# Copy compiled static assets from builder stage
COPY --from=builder /app/dist /usr/share/nginx/html

# Expose port 3000 for React web player
EXPOSE 3000

CMD ["nginx", "-g", "daemon off;"]

