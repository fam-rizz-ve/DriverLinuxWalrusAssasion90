# Guida alla pubblicazione nei repository

Questa guida spiega come pubblicare **Walrus LCD Driver** dopo aver creato il tag `v1.0.0`.

---

## 1. GitHub Releases (automatico)

Con il workflow `.github/workflows/release.yml`, basta pushare un tag `v*`:

```bash
git tag -a v1.0.0 -m "Release v1.0.0"
git push origin v1.0.0
```

GitHub Actions genererà e allegherà automaticamente alla Release:
- `walrus-lcd-driver-1.0.0.tar.gz` e `.zip` (sorgenti)
- `walrus-lcd-driver_1.0.0_all.deb` (Debian / Ubuntu)
- `walrus-lcd-driver-1.0.0-1-any.pkg.tar.zst` (Arch Linux)
- `WalrusLCD-1.0.0-x86_64.AppImage` (eseguibile portatile)
- `SHA256SUMS.txt`

---

## 2. Arch Linux (AUR)

File pronti: `packaging/arch/PKGBUILD` e `packaging/arch/.SRCINFO`.

1. Crea un account su [aur.archlinux.org](https://aur.archlinux.org/) e aggiungi la tua chiave SSH.
2. Dopo aver pubblicato il tag `v1.0.0` su GitHub, aggiorna `sha256sums` nel `PKGBUILD`:
   ```bash
   cd packaging/arch
   updpkgsums
   makepkg --printsrcinfo > .SRCINFO
   ```
3. Pubblica su AUR:
   ```bash
   git clone ssh://aur@aur.archlinux.org/walrus-lcd-driver.git aur-repo
   cp PKGBUILD .SRCINFO aur-repo/
   cd aur-repo
   git add PKGBUILD .SRCINFO
   git commit -m "Initial upload: walrus-lcd-driver 1.0.0"
   git push
   ```

Poi gli utenti Arch potranno installare con: `yay -S walrus-lcd-driver` o `paru -S walrus-lcd-driver`.

---

## 3. Flatpak / Flathub

File pronti:
- `packaging/flatpak/io.github.fam_rizz_ve.WalrusLCD.yml`
- `packaging/flatpak/io.github.fam_rizz_ve.WalrusLCD.metainfo.xml`

1. Calcola lo `sha256` del tarball di `psutil` e sostituiscilo nel manifest (al posto degli zeri).
2. Per un test locale o creare un file `.flatpak`:
   ```bash
   flatpak-builder --repo=repo --force-clean build-dir packaging/flatpak/io.github.fam_rizz_ve.WalrusLCD.yml
   flatpak build-bundle repo WalrusLCD-1.0.0.flatpak io.github.fam_rizz_ve.WalrusLCD
   ```
3. Per la pubblicazione ufficiale su **Flathub**, apri una Pull Request su `https://github.com/flathub/flathub` seguendo la [documentazione Flathub](https://docs.flathub.org/docs/for-app-authors/submission).

---

## 4. Debian / Ubuntu (`apt`)

Un pacchetto entra nei repository **ufficiali** Debian/Ubuntu solo tramite sponsorship di un Debian Developer (processo lungo). Per offrire subito `apt install`:

- **Opzione A (più rapida):** scaricare il `.deb` dalla GitHub Release ed eseguire:
  ```bash
  sudo apt install ./walrus-lcd-driver_1.0.0_all.deb
  ```
- **Opzione B (PPA Launchpad o repo APT su GitHub Pages):** puoi pubblicare il `.deb` in una directory firmata con GPG (`dpkg-scanpackages` + `Release` + `InRelease`) su GitHub Pages o su un PPA Launchpad.
