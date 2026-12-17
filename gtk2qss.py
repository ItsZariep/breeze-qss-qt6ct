#!/usr/bin/env python3

import argparse, configparser, os, pathlib, re, sys

# Qt selector -> GTK selector. Edit here if breeze-gtk renames something.
MAP = {
"QToolTip": "tooltip",
"QMenuBar::item": "menubar > menuitem",
"QMenuBar::item:selected": "menubar > menuitem:hover",
"QMenu": "menu",
"QMenu::item": "menu menuitem",
"QMenu::item:selected": "menu menuitem:hover",
"QPushButton": "button",
"QPushButton:checked": "button:checked",
"QPushButton:hover": "button:hover",
"QPushButton:pressed": "button:active",
"QLineEdit": "entry",
"QLineEdit:focus": "entry:focus",
"QComboBox": "button",
"QComboBox:hover": "button:hover",
"QHeaderView::section": "treeview.view header button",
"QTabBar::tab:top": "notebook > header.top > tabs > tab",
"QTabBar::tab:top:selected": "notebook > header.top > tabs > tab:checked",
"QProgressBar": "progressbar trough",
"QProgressBar::chunk": "progressbar progress",
"QSlider::groove:horizontal": "scale trough",
"QSlider::sub-page:horizontal": "scale highlight",
"QSlider::handle:horizontal": "scale slider",
"QScrollBar::handle": "scrollbar slider",
"QToolBar": "toolbar",
}

# Properties Qt needs that GTK expresses differently.
EXTRA = {
"QMenu::item": {"padding": "4px 28px"},
"QMenuBar::item:selected": {"color": "palette(highlighted-text)"},
"QLineEdit": {"min-height": "20px", "padding": "4px 8px"},
"QComboBox": {"min-height": "20px", "padding": "4px 8px"},
"QProgressBar": {"text-align": "center"},
"QSlider::groove:horizontal": {"height": "4px"},
"QSlider::handle:horizontal": {"width": "16px", "height": "16px", "margin": "-7px 0", "border-radius": "8px"},
"QScrollBar::handle": {"background": "palette(mid)", "border-radius": "4px", "margin": "4px"},
}
FIXED = """
QWidget { selection-background-color: palette(highlight); selection-color: palette(highlighted-text); }
QScrollBar { background: transparent; border: none; }
QScrollBar:vertical { width: 16px; }
QScrollBar:horizontal { height: 16px; }
QScrollBar::handle:vertical { min-height: 30px; }
QScrollBar::handle:horizontal { min-width: 30px; }
QScrollBar::handle:hover { background: palette(highlight); }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
QAbstractItemView::item:selected { background: palette(highlight); color: palette(highlighted-text); }
"""
KEEP = re.compile(r"^(color|background|background-color|border(-(top|bottom|left|right))?(-(color|style|width))?|border-radius|padding(-\w+)?|min-height|min-width)$")

OVERRIDES = """
QPushButton:pressed, QToolButton:pressed { border: 1px solid palette(highlight); border-radius: 5px; background: palette(highlight); color: palette(highlighted-text); }

QMenu::item { border: 1px solid transparent; border-radius: 4px; background: transparent; }
QMenu::item:selected, QMenuBar::item:selected, QMenuBar::item:pressed { border-color: palette(highlight); background: palette(highlight); color: palette(highlighted-text); }
QMenu::item:disabled:selected { border-color: transparent; background: transparent; color: palette(mid); }
"""

def load(path, seen=()):
	text = re.sub(r"/\*.*?\*/", "", path.read_text(), flags=re.S)
	def inc(m):
		p = path.parent / m[1]
		return load(p, (*seen, path)) if p.is_file() and p not in seen else ""
	return re.sub(r"""@import\s+(?:url\()?["']([^"']+)["']\)?\s*;""", inc, text)

def role(name, prop):
	# GTK named color -> QPalette role.
	n = name.replace("_breeze", "")
	if "tooltip" in n: return "tooltip-text" if re.search("text|fg|foreground", n) else "tooltip-base"
	if "border" in n: return "mid"
	if re.search("decoration|selected_bg", n): return "highlight"
	if "selected" in n: return "highlighted-text"
	fg = re.search("fg|foreground|text", n)
	if "button" in n: return "button-text" if fg else "button"
	if re.search("base|view_bg|content", n): return "text" if fg else "base"
	return "window-text" if fg else "window"

def color(expr, prop):
	# palette() cannot blend, so alpha()/mix() are snapped to the nearest role.
	names = re.findall(r"@(\w+)", expr)
	if not names: return None
	r = role(names[0], prop)
	a = re.match(r"alpha\(.*,\s*([\d.]+)\)$", expr)
	if a and float(a[1]) < 0.7:
		if r == "highlight": r = "midlight"
		elif r.endswith("text"): r = "mid" if "border" in prop or float(a[1]) > 0.15 else "midlight"
	if expr.startswith("mix("):
		r = "mid" if "border" in prop else role(names[0], prop)
	return f"palette({r})"

COLOR = re.compile(r"(?:alpha|mix|shade)\((?:[^()]|\([^()]*\))*\)|@\w+")

def value(prop, v):
	v = v.replace("!important", "").strip()
	if v.startswith("linear-gradient"):          # first layer is the tint
		m = COLOR.search(v)
		return color(m[0], prop) if m else None
	v = COLOR.sub(lambda m: color(m[0], prop) or "transparent", v)
	v = re.sub(r"([\d.]+)mm", lambda m: f"{round(float(m[1])*96/25.4)}px", v)
	if re.search(r"url\(|gradient|-gtk|calc\(|rgba?\(|#[0-9a-fA-F]{3}|%", v): return None
	return v

def parse(css):
	rules = {}
	for sel, body in re.findall(r"([^{}@;][^{}]*)\{([^{}]*)\}", re.sub(r"@(define-color|import)[^;]*;", "", css)):
		decls = [d.split(":", 1) for d in body.split(";") if ":" in d]
		for s in sel.split(","):
			r = rules.setdefault(" ".join(s.split()), {})
			for k, v in decls:
				k = k.strip()
				if k == "background-image" and "gradient" in v: k = "background"
				if not KEEP.match(k): continue
				if k in ("border", "padding", "background"):   # shorthand resets longhands
					for old in [o for o in r if o.startswith(k + "-")]: del r[old]
				out = value(k, v)
				if out: r[k] = out
	return rules

# QSS key -> breeze-icons names, first match wins
ICONS = {k: (f"{n}-symbolic", n) for k, n in dict(up="arrow-up", down="arrow-down",
	left="arrow-left", right="arrow-right", close="window-close").items()}
ICON_QSS = """
QAbstractSpinBox { min-height: 20px; padding: 4px 24px 4px 8px; border: 1px solid palette(mid); border-radius: 5px; background: palette(base); }
QAbstractSpinBox:hover, QAbstractSpinBox:focus { border-color: palette(highlight); }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { subcontrol-origin: border; width: 22px; border: none; background: transparent; }
QAbstractSpinBox::up-button { subcontrol-position: top right; }
QAbstractSpinBox::down-button { subcontrol-position: bottom right; }
QAbstractSpinBox::up-arrow { image: url("@up@"); width: 12px; height: 12px; }
QAbstractSpinBox::down-arrow { image: url("@down@"); width: 12px; height: 12px; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow { image: url("@down@"); width: 16px; height: 16px; }
QMenu::right-arrow { image: url("@right@"); width: 16px; height: 16px; }
QToolButton::menu-indicator, QToolButton::menu-arrow { image: url("@down@"); width: 12px; height: 12px; }
QToolButton::up-arrow { image: url("@up@"); }
QToolButton::down-arrow { image: url("@down@"); }
QToolButton::left-arrow { image: url("@left@"); }
QToolButton::right-arrow { image: url("@right@"); }
QTreeView::branch:has-children:closed { image: url("@right@"); }
QTreeView::branch:has-children:open { image: url("@down@"); }
QTabBar::close-button, QDockWidget { titlebar-close-icon: url("@close@"); }
QTabBar::close-button { image: url("@close@"); }
"""

def icons(mode, theme, root, written):
	base = pathlib.Path(root) / theme / "actions" / "16"
	user = pathlib.Path("~/.config/qss/breeze").expanduser()
	paths = {}
	for key, names in ICONS.items():
		src = next((base / f"{n}.svg" for n in names if (base / f"{n}.svg").is_file()), None)
		if src is None:
			sys.exit(f"icon {names[-1]} not found in {base} (is breeze-icons installed?)")
		if mode == "user":
			user.mkdir(parents=True, exist_ok=True)
			dst = user / f"{key}.svg"
			if not dst.exists():
				dst.write_bytes(src.read_bytes())  # keeps your edits
				written.append(dst)
			src = dst
		paths[key] = src.as_posix()
	return re.sub(r"@(\w+)@", lambda m: paths[m[1]], ICON_QSS)

ROLES = dict(
	trough="palette(midlight)", trough_border="palette(midlight)", fill="palette(highlight)",
	accent="palette(highlight)", handle="palette(button)", handle_border="palette(light)",
	check_border="palette(light)", tab="palette(window)", pane="palette(button)",
	tab_border="palette(midlight)")

def tick_color():
	def ini(path):
		c = configparser.ConfigParser(interpolation=None, strict=False)
		c.read(path)
		return c
	conf = ini(pathlib.Path("~/.config/qt6ct/qt6ct.conf").expanduser())
	scheme = os.path.expandvars(conf.get("Appearance", "color_scheme_path", fallback=""))
	colors = ini(pathlib.Path(scheme).expanduser()).get("ColorScheme", "active_colors", fallback="").split(",")
	if len(colors) > 13:  # index 13 is HighlightedText
		return "#" + colors[13].strip()[-6:]
	print("warning: no qt6ct color scheme found, using white check marks", file=sys.stderr)
	return "#ffffff"

MARKS = dict(
	check='<path d="M3.5 8.5l3 3 6-7" fill="none" stroke="{}" stroke-width="2"/>',
	dash='<path d="M4 8h8" fill="none" stroke="{}" stroke-width="2"/>',
	dot='<circle cx="8" cy="8" r="3.5" fill="{}"/>')

WIDGET_QSS = """
QProgressBar { min-height: 6px; max-height: 6px; border: 1px solid @trough_border@; border-radius: 3px; background: @trough@; padding: 0; color: transparent; }
QProgressBar:horizontal { min-height: 4px; max-height: 4px; }
QProgressBar:vertical { min-width: 4px; max-width: 4px; }
QProgressBar::chunk { border: 1px solid @accent@; border-radius: 3px; background: @fill@; margin: -1px; }

QSlider::groove:horizontal { height: 4px; border: 1px solid @trough_border@; border-radius: 3px; background: @trough@; }
QSlider::groove:vertical { width: 4px; border: 1px solid @trough_border@; border-radius: 3px; background: @trough@; }
QSlider::sub-page:horizontal, QSlider::add-page:vertical { border: 1px solid @accent@; border-radius: 3px; background: @fill@; }
QSlider::add-page:horizontal, QSlider::sub-page:vertical { border: 1px solid @trough_border@; border-radius: 3px; background: @trough@; }
QSlider::handle:horizontal, QSlider::handle:vertical { width: 14px; height: 14px; border: 1px solid @handle_border@; border-radius: 8px; background: @handle@; }
QSlider::handle:horizontal { margin: -6px 0; }
QSlider::handle:vertical { margin: 0 -6px; }
QSlider::handle:hover, QSlider::handle:pressed { border-color: @accent@; }
QSlider:horizontal { min-height: 18px; }
QSlider:vertical { min-width: 18px; }

QCheckBox::indicator, QGroupBox::indicator, QAbstractItemView::indicator, QMenu::indicator:non-exclusive { width: 14px; height: 14px; border: 1px solid @check_border@; border-radius: 4px; background: @handle@; }
QRadioButton::indicator, QMenu::indicator:exclusive { width: 14px; height: 14px; border: 1px solid @check_border@; border-radius: 8px; background: @handle@; }
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: @accent@; }
QCheckBox::indicator:checked, QGroupBox::indicator:checked, QAbstractItemView::indicator:checked, QMenu::indicator:non-exclusive:checked { border-color: @accent@; background: @accent@; image: url("@check@"); }
QCheckBox::indicator:indeterminate, QAbstractItemView::indicator:indeterminate { border-color: @accent@; background: @accent@; image: url("@dash@"); }
QRadioButton::indicator:checked, QMenu::indicator:exclusive:checked { border-color: @accent@; background: @accent@; image: url("@dot@"); }
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled { border-color: @trough_border@; background: @trough@; }

QTabWidget::pane { border: 1px solid @tab_border@; background: @pane@; }
QTabWidget::pane:top { top: -1px; }
QTabWidget::pane:bottom { bottom: -1px; }
QTabWidget::pane:left { left: -1px; }
QTabWidget::pane:right { right: -1px; }
QTabBar::tab:top, QTabBar::tab:bottom, QTabBar::tab:left, QTabBar::tab:right { background: @tab@; border: 1px solid transparent; padding: 5px 10px; }
QTabBar::tab:top:selected { background: @pane@; border-color: @tab_border@; border-top: 3px solid @accent@; border-bottom: none; }
QTabBar::tab:bottom:selected { background: @pane@; border-color: @tab_border@; border-bottom: 3px solid @accent@; border-top: none; }
QTabBar::tab:left:selected { background: @pane@; border-color: @tab_border@; border-left: 3px solid @accent@; border-right: none; }
QTabBar::tab:right:selected { background: @pane@; border-color: @tab_border@; border-right: 3px solid @accent@; border-left: none; }
"""

def widgets(folder, keep):
	values, tick = dict(ROLES), tick_color()
	folder = pathlib.Path(folder).expanduser().resolve()
	folder.mkdir(parents=True, exist_ok=True)
	written = []
	for name, shape in MARKS.items():
		dst = folder / f"{name}.svg"
		if not (keep and dst.exists()):
			dst.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">'
				+ shape.format(tick) + "</svg>\n")
			written.append(dst)
		values[name] = dst.as_posix()
	return re.sub(r"@(\w+)@", lambda m: values[m[1]], WIDGET_QSS), written

RULE = re.compile(r"(?m)^([^{}\n/][^{}]*?)\s*\{([^{}]*)\}")
CONTAINERS = "QGroupBox, QTabWidget::pane, QAbstractScrollArea"

def set_radius(qss, radius, scrollbar_width):
	# Replaces every non-zero corner, so "5px 5px 0 0" (tabs) keeps its flat bottom.
	# Sliders are left alone: their radius follows their size (round handle, pill groove).
	def rule(m):
		sel = m[1]
		if sel.startswith(("QSlider", "QRadioButton")): return m[0]  # keep round
		r = radius
		if sel.startswith("QScrollBar::handle"):  # Qt draws square corners if radius > half
			r = min(r, max(scrollbar_width - 8, 0) // 2)
		if sel.startswith("QProgressBar"):
			r = min(r, 3)
		return re.sub(r"(border-radius:)([^;}]*)", lambda d: d[1] + re.sub(
			r"[\d.]+(?:px|pt|em)?", lambda n: f"{r}px" if float(re.match(r"[\d.]+", n[0])[0]) else "0", d[2]), m[0])
	return RULE.sub(rule, qss)

def settings(a):
	# Extra rules appended last, so they win over everything generated above.
	out = []
	if a.container_borders is not None:
		border = "1px solid palette(mid)" if a.container_borders else "none"
		radius = 5 if a.radius is None else a.radius
		extra = f" border-radius: {radius}px;" if a.container_borders else ""
		out.append(f"{CONTAINERS} {{ border: {border};{extra} }}")
		if a.container_borders:  # leave room for the group box title
			out.append("QGroupBox { margin-top: 1.2em; padding-top: 4px; }\n"
				"QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 3px; }")
	if a.scrollbar_width is not None:
		out.append(f"QScrollBar:vertical {{ width: {a.scrollbar_width}px; }}\n"
			f"QScrollBar:horizontal {{ height: {a.scrollbar_width}px; }}")
	return out

def size(minimum):
	def parse_size(text):
		n = int(text)
		if n < minimum: raise argparse.ArgumentTypeError(f"must be at least {minimum}")
		return n
	return parse_size

def main():
	ap = argparse.ArgumentParser(description=__doc__)
	ap.add_argument("css", nargs="?", default="/usr/share/themes/Breeze/gtk-3.0/gtk.css")
	ap.add_argument("-o", "--output", default="~/.config/qt6ct/qss/breeze.qss")
	ap.add_argument("--icons", choices=["system", "user", "none"], default="system",
		help="system: reference breeze-icons; user: copy into ~/.config/qss/breeze")
	ap.add_argument("--theme", choices=["breeze", "breeze-dark"], default="breeze-dark")
	ap.add_argument("--icon-root", default="/usr/share/icons")
	style = ap.add_argument_group("style settings (omit to keep the theme's look)")
	style.add_argument("--radius", type=size(0), metavar="PX",
		help="corner radius for buttons, inputs, menus, etc.; 0 = square")
	style.add_argument("--container-borders", action=argparse.BooleanOptionalAction,
		help="borders around group boxes, tab panes and scroll areas")
	style.add_argument("--scrollbar-width", type=size(10), metavar="PX",
		help="scrollbar thickness (default 16)")
	a = ap.parse_args()
	css = load(pathlib.Path(a.css).expanduser())
	rules = parse(css)
	out, missing = ["/* Generated by breeze-qss - do not edit */", FIXED], []
	for qt, gtk in MAP.items():
		if gtk not in rules: missing.append(gtk)
		d = dict(rules.get(gtk, {}))
		if qt.startswith("QSlider"):  # GTK min sizes break Qt sliders
			d.pop("min-width", None); d.pop("min-height", None)
		d.update(EXTRA.get(qt, {}))
		if d: out.append(qt + " {\n" + "".join(f"    {k}: {v};\n" for k, v in d.items()) + "}")
	if len(missing) > len(MAP) // 2: sys.exit("this does not look like Breeze's gtk.css; nothing written")
	if missing: print("warning: not found in CSS:", ", ".join(sorted(set(missing))), file=sys.stderr)
	out.append(OVERRIDES)

	dest = pathlib.Path(a.output).expanduser()
	assets = "~/.config/qss/breeze" if a.icons == "user" else dest.parent / "breeze-assets"
	qss, written = widgets(assets, a.icons == "user")
	out.append(qss)
	if a.icons != "none":
		out.append(icons(a.icons, a.theme, a.icon_root, written))
	out += settings(a)
	text = "\n".join(out) + "\n"
	if a.radius is not None:
		text = set_radius(text, a.radius, a.scrollbar_width or 16)
	dest.parent.mkdir(parents=True, exist_ok=True)
	dest.write_text(text)
	written.append(dest)

	for path in written:
		print("wrote", path)

main()