export default {
  output: "export",
  env: { NEXT_PUBLIC_DASHBOARD_REVISION: process.env.RENDER_GIT_COMMIT?.slice(0,12) ?? "" },
  devIndicators: false,
  experimental: { cpus: 2 },
};

