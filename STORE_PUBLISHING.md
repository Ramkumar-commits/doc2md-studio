# Publishing Doc2MD Studio to Microsoft Store & GitHub Releases

## 1. Automated GitHub Releases

Push a semantic version tag (e.g., `v1.0.0`):

```powershell
git tag v1.0.0
git push origin v1.0.0
```

`.github/workflows/release-windows.yml` will automatically:
1. Run `ruff`, `mypy`, `bandit`, `pip-audit`, and `pytest`.
2. Build standalone `dist/Doc2MDStudio.exe` on `windows-latest`.
3. Generate `SHA256SUMS.txt`.
4. Attach both artifacts to a GitHub Release.

## 2. Microsoft Store (MSIX) Submission

1. Register an Individual Developer account in **Microsoft Partner Center**.
2. Reserve your app name (`Doc2MD Studio`) and copy your assigned **Package Identity Name**, **Publisher ID**, and **Publisher Display Name**.
3. Update `packaging/AppxManifest.xml` with those three values.
4. Create Store visual assets in `packaging/Assets/`:
   - `StoreLogo.png` (50x50)
   - `Square44x44Logo.png` (44x44)
   - `Square150x150Logo.png` (150x150)
   - `Wide310x150Logo.png` (310x150)
5. Copy `dist/Doc2MDStudio.exe`, `packaging/AppxManifest.xml`, and `packaging/Assets/` into a staging folder and pack with the Windows SDK `makeappx.exe`:
   ```powershell
   makeappx pack /d .\msix_stage /p Doc2MDStudio.msix
   ```
   *(Microsoft Store automatically signs `.msix` packages on upload.)*
6. **Monetization setup (Freemium + One-Time Pro Unlock):**
   - Set base app price to **Free**.
   - Create a Durable Add-On SKU matching `doc2md_studio_pro_lifetime` (e.g., $9.00 one-time).
   - Wire `LicenseManager.verify_microsoft_store_license()` in `src/doc2md_studio/ui/licensing.py` to `winrt.windows.services.store.StoreContext` for production Store builds.
7. Paste the contents of `PRIVACY.md` into the Store Privacy Policy field.
