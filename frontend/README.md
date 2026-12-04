# Resolve AI storefront

The React + Vite frontend serves the demo storefront at `/`. Studio Shop reads sample products, categories and their image URLs from the local Django API. Run and seed Django using the backend README before testing the product list.

From the project root:

```sh
nvm use
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173 on the development computer. Run `npm run lint` and `npm run build` to check changes. See the [homepage milestone](docs/STOREFRONT_HOMEPAGE.md) for browser test steps, implementation details and known limits. See the [project README](../README.md) to run the Django backend separately.
