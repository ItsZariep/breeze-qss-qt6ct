# Breeze-like QSS for Qt6ct

## Why?

Breeze requires many dependencies, not worth it if you don't use a KDE app but want breeze for Qt apps.

from `pacman -Si breeze`

```
Depends On      : breeze-icons  frameworkintegration  glibc  kcmutils  kcolorscheme  kconfig  kcoreaddons  kdecoration
                  kguiaddons  ki18n  kiconthemes  kirigami  kwidgetsaddons  kwindowsystem  libstdc++  qt6-base
                  qt6-declarative  qt6-svg  breeze-cursors
```

## Usage
Download breeze.qss and drop it to `.config/qt6ct/qss/breeze.qss`

## Build
### Dependencies

- breeze-gtk (build-only)
- breeze-icons (mandatory for prebuild, see below)

## Usage

```
python3 gtk2qss.py # system icons, breeze-dark
```
```
python3 gtk2qss.py --theme breeze # for light icon schemes
```
```
python3 gtk2qss.py --icons user # copy to ~/.config/qss/breeze and use those
```
```
python3 gtk2qss.py --icons none # Fusion arrows
```