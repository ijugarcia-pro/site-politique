// Site statique : tout est calculé au build, à partir des JSON exportés par le pipeline.
import { defineConfig } from 'astro/config';

export default defineConfig({
  site: 'https://vote.garcia-lab.cloud',
  trailingSlash: 'always',
  build: { format: 'directory' },
});
