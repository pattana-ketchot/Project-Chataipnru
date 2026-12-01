# Frontend image (Next.js)
#
#   docker build -f frontend/Dockerfile \
#     --build-arg NEXT_PUBLIC_API_URL=https://your-domain/api -t course-advisor-frontend frontend
#

# ---------- ขั้นติดตั้ง dependency ----------
FROM node:20-slim AS deps
WORKDIR /app
COPY package.json package-lock.json ./
# npm ci ติดตั้งตาม lock file เป๊ะๆ (ต่างจาก npm install ที่อาจเลื่อนเวอร์ชัน)
RUN npm ci

# ---------- ขั้น build ----------
FROM node:20-slim AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .

ARG NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL

# BACKEND_ORIGIN ไม่ต้องมาตอน build — app/api/[...path]/route.ts อ่านตอนรันจริง
# จึงตั้งผ่าน environment ของคอนเทนเนอร์ได้เลย ไม่ต้อง build image ใหม่เมื่อย้าย backend
# (ต่างจากตอนที่ยังใช้ rewrites ซึ่งฝังปลายทางลงไฟล์ตั้งแต่ตอน build)

ENV NEXT_TELEMETRY_DISABLED=1

RUN npm run build

# ---------- ขั้นรันจริง ----------
FROM node:20-slim AS runner
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0

# "/app/public: not found" ถ้าวันหลังเพิ่มโฟลเดอร์นี้ ต้องเพิ่มบรรทัดคัดลอกด้วย
COPY --from=builder --chown=node:node /app/.next/standalone ./
COPY --from=builder --chown=node:node /app/.next/static ./.next/static

USER node
EXPOSE 3000
CMD ["node", "server.js"]
