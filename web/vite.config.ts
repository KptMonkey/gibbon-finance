import adapter from '@sveltejs/adapter-auto';
import { sveltekit } from '@sveltejs/kit/vite';
import { createLogger, defineConfig } from 'vite';

// Vite logs the URL of a failed proxy request. The plan request carries the amount in its query.
const logger = createLogger();
const logError = logger.error;
logger.error = (message, options) =>
	logError(message.replace(/(http proxy error: [^?\s]*)\?[^\s\u001b]*/, '$1'), options);

export default defineConfig({
	customLogger: logger,
	plugins: [
		sveltekit({
			compilerOptions: {
				// Force runes mode for the project, except for libraries. Can be removed in svelte 6.
				runes: ({ filename }) =>
					filename.split(/[/\\]/).includes('node_modules') ? undefined : true
			},

			// Only local origins. No default-src yet: Vite dev inline styles and HMR need care.
			csp: {
				directives: {
					'connect-src': ['self'],
					'img-src': ['self', 'data:'],
					'font-src': ['self'],
					'form-action': ['self'],
					// No other page may frame the app. The dev server sends the CSP as a header, where this counts.
					'frame-ancestors': ['none']
				}
			},

			// adapter-auto only supports some environments, see https://svelte.dev/docs/kit/adapter-auto for a list.
			// If your environment is not supported, or you settled on a specific environment, switch out the adapter.
			// See https://svelte.dev/docs/kit/adapters for more information about adapters.
			adapter: adapter()
		})
	],
	server: {
		// The browser only calls /api/*. Vite forwards it to the local backend.
		proxy: { '/api': 'http://127.0.0.1:8000' },
		// The app is same-origin. Vite's default CORS would let a page on another local port read /api.
		cors: false
	}
});
