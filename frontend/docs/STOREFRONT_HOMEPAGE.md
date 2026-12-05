# Storefront homepage

**Status:** Implemented and tested locally on December 4, 2026. Studio Shop now loads catalog data and illustrations from Django. This is the homepage slice of the visual foundation, not the complete shopping or support flow.

## What shipped

- Responsive Studio Shop header, mobile menu, hero, category shortcuts, featured products, store policies, footer, and floating **Get help** launcher.
- Four synthetic products across Workspace, Lighting and Home. Search matches a product name or category. Category filters work on the homepage, and Clear filters restores the four products.
- Product and policy previews use dialogs. Product cards and previews add items to the [bag and demo checkout](DEMO_CHECKOUT.md). The [support assistant](SUPPORT_ASSISTANT_UI.md) uses scripted replies and sends nothing. The Account link opens the [customer account pages](CUSTOMER_ACCOUNTS.md).

## How it works

`frontend/src/main.jsx` renders `Storefront.jsx` at the frontend entry point. `Storefront.jsx` fetches `/api/products/?featured=true` and `/api/categories/` through the Vite proxy, renders the image URLs from the API, and owns local filter state. `storefront.css` holds the homepage layout, palette and breakpoints. The previous starter component remains in the source tree but is not the frontend entry point.

The homepage shell does not require customer records or sign-in. Its catalog needs Django and the seeded PostgreSQL records; if the API is unavailable, the page shows an error and retry instead of falling back to hard-coded products. Search and filters are not persisted in the URL yet; that belongs to the planned catalog route. See the [backend README](../../backend/README.md) for setup and seed steps.

## Run it

Follow the backend seed steps and the [frontend setup](../README.md), then visit http://localhost:5173 on the development computer.

## Verify it

- Run `npm run lint` and `npm run build`. Both passed.
- Desktop Chrome at 1280 px: confirm four products render, with no horizontal overflow. Choose Workspace to see only Studio Desk Mat, then clear the filter to return to four cards.
- Search for “mug” and confirm Sunday Ceramic Mug is the only result. Open its preview and close it with the close button.
- Mobile emulation in Chrome at 390 px: confirm no horizontal overflow, expand Menu, then open **Get help** and confirm it explains that order lookup and live chat are not connected.
- Confirm the browser requests the two catalog APIs and loads four local SVG images from their API-provided paths. This check and the desktop and mobile browser checks above passed. These are smoke checks, not a full accessibility, cross-browser or device audit.

## Next

The account milestone now handles sign-up, sign-in and profile editing. The [saved address book](SAVED_ADDRESSES.md) is also available; password recovery remains pending. Cart and demo checkout are implemented. [Customer order history and demo tracking](ORDER_TRACKING.md) are implemented. Dedicated catalog routes, live support and AI come later.

## Studio photography refresh

The homepage now leads with “Make your studio a better place,” a real home recording setup, and an inspiration section showing stand-mounted lighting and audio equipment. The gear pictured there is not represented as inventory. Existing demo products have representative photos in their homepage cards and quick-view dialog. Search, categories, availability, prices, bag, checkout, receipts, and the support UI are unchanged. This is a homepage-only change: product names, stock, and image URLs in the Django catalog were not changed. Checkout and existing receipts still use catalog images.

The photos are stored locally in `frontend/public/studio-photos/` so the storefront does not make third-party photo requests. Sources under the [Pexels license](https://www.pexels.com/license/):

- [hero.jpg](https://www.pexels.com/photo/modern-minimalist-home-office-setup-with-sunlight-31726553/)
- [lighting.jpg](https://www.pexels.com/photo/black-woman-using-smartphone-on-tripod-with-ring-lamp-6954103/)
- [audio.jpg](https://www.pexels.com/photo/minimalist-home-office-with-microphone-setup-31726566/)
- [lamp.jpg](https://www.pexels.com/photo/silver-macbook-air-and-goose-neck-lamp-939331/)
- [mug.jpg](https://www.pexels.com/photo/ceramic-mug-on-white-table-6312133/)
- [mat.jpg](https://www.pexels.com/photo/modern-mechanical-keyboard-on-felt-desk-mat-30836161/)
- [tray.jpg](https://www.pexels.com/photo/black-framed-eyeglasses-beside-keys-on-brown-wooden-tray-8364553/)

Check locally: open the homepage, verify all seven photos on desktop and mobile, use the shop CTA, open a product preview, and verify search and the support launcher. Run `npm test`, `npm run lint`, and `npm run build` from `frontend/`.

Verified: all five frontend tests, lint, and production build passed. Headless Chrome at 1440px and 375px verified all seven local photos, the shop CTA, product preview, search, and the support launcher.

Visual refinement: the hero and microphone detail now come from the same warm, daylight-lit studio shoot, paired with a ring-light photo in similar tones. The photo strips retain more vertical room for the stands and gear.

### Backend demo catalog photos

The 50-product deployment also uses representative real photos from
[Pexels](https://www.pexels.com/license/) and [Unsplash](https://unsplash.com/license).
See [the image source and product manifest](../../backend/catalog/demo/photo_manifest.json).
Similar products share photos; these are not exact SKU images or listings for
real items. The product-to-photo mapping lives on Django Product records.
Files are self-hosted JPEG photos in inert SVG containers to match the existing
catalog URL validator and allow static delivery without third-party requests.
Leave the original illustrations in place for existing order snapshots.
