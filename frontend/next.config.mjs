/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Produce a self-contained server in .next/standalone so the Docker image
  // runs `node server.js` without a full node_modules install.
  output: "standalone",
};
export default nextConfig;