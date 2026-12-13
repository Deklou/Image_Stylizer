"""Contrôles compacts et éditeur de palette dédié."""

from pathlib import Path

from PIL import Image
from PIL.ImageQt import ImageQt
from PySide6.QtCore import Qt, QTimer, QSize, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QDialog, QDialogButtonBox, QFileDialog,
    QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea,
    QSizePolicy, QSpinBox, QToolButton, QVBoxLayout, QWidget,
)

from palette_engine import (
    DEFAULT_PALETTE, MAX_COLORS, extract_palette, generated_palette,
    normalize_palette, shade_rows,
)
from processor import process_image
from spatial_harmony import harmonize_from_file


def reference_start_dir(dialog):
    settings = getattr(dialog.parent(), "settings", None)
    if settings is not None:
        directory = settings.value("ui/reference_dir", "", type=str)
        if directory and Path(directory).is_dir():
            return directory
    return ""


def remember_reference_dir(dialog, path):
    settings = getattr(dialog.parent(), "settings", None)
    if settings is not None:
        settings.setValue("ui/reference_dir", str(Path(path).resolve().parent))


class EffectPanel(QFrame):
    """Activation de l'effet et affichage des réglages indépendants."""
    toggled = Signal(bool)
    expanded_changed = Signal(bool)

    def __init__(self, title, checked=True, expanded=False, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.StyledPanel)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 5, 8, 5)
        outer.setSpacing(3)
        header = QHBoxLayout()
        self.check = QCheckBox()
        self.check.setAccessibleName("Activer " + title)
        self.check.setToolTip("Activer ou désactiver l'effet")
        self.check.setChecked(checked)
        header.addWidget(self.check)
        self.fold = QToolButton()
        self.fold.setText(title)
        self.fold.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.fold.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.fold.setCheckable(True)
        self.fold.setAutoRaise(True)
        self.fold.setToolTip("Afficher ou masquer les réglages")
        header.addWidget(self.fold, 1)
        outer.addLayout(header)
        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 3, 0, 2)
        self.body_layout.setSpacing(4)
        outer.addWidget(self.body)
        self.body.setEnabled(checked)
        self.check.toggled.connect(self.body.setEnabled)
        self.check.toggled.connect(self.toggled.emit)
        self.fold.toggled.connect(self._fold_changed)
        self.fold.setChecked(expanded)
        self._fold_changed(expanded)

    def _fold_changed(self, expanded):
        self.body.setVisible(expanded)
        self.fold.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)
        self.expanded_changed.emit(expanded)

    def set_expanded(self, expanded):
        self.fold.setChecked(expanded)

    def isChecked(self):
        return self.check.isChecked()

    def setChecked(self, checked):
        self.check.setChecked(checked)


class PaletteStrip(QWidget):
    def __init__(self, colors=(), parent=None):
        super().__init__(parent)
        self.colors = tuple(colors)
        self.setMinimumHeight(20)
        self.setMaximumHeight(24)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def sizeHint(self):
        return QSize(140, 22)

    def set_colors(self, colors):
        self.colors = tuple(colors)
        self.update()

    def paintEvent(self, event):
        if not self.colors:
            return
        painter = QPainter(self)
        n = len(self.colors)
        for i, value in enumerate(self.colors):
            color = QColor(value) if isinstance(value, str) else QColor(*value)
            left = round(i * self.width() / n)
            right = round((i + 1) * self.width() / n)
            gap = 1 if self.width() / n >= 3 else 0
            painter.fillRect(left, 0, max(0, right - left - gap), self.height(), color)
        painter.end()


class PaletteDialog(QDialog):
    def __init__(self, colors, parameters, original=None, result=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Modifier la palette")
        self.resize(1030, 650)
        self.setMinimumSize(680, 460)
        self.colors = normalize_palette(colors)
        self.parameters = dict(parameters)
        self.levels = int(parameters["poster_levels"])
        self.original = original
        self.result = result
        self.preview_source = original.copy() if original is not None else None
        if self.preview_source is not None:
            self.preview_source.thumbnail((640, 480), Image.Resampling.LANCZOS)
        self.preview_pixmap = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(180)
        self.timer.timeout.connect(self.refresh_preview)

        outer = QVBoxLayout(self)
        columns = QHBoxLayout()
        outer.addLayout(columns, 1)
        left = QVBoxLayout()
        columns.addLayout(left, 1)
        intro = QLabel("Clique sur une couleur pour la modifier. Les nuances sont générées automatiquement selon les niveaux de postérisation.")
        intro.setWordWrap(True)
        left.addWidget(intro)
        self.count_label = QLabel()
        left.addWidget(self.count_label)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        rows = QWidget()
        self.rows_layout = QVBoxLayout(rows)
        self.rows_layout.setAlignment(Qt.AlignTop)
        self.rows_layout.setContentsMargins(2, 2, 2, 2)
        self.rows_layout.setSpacing(5)
        scroll.setWidget(rows)
        left.addWidget(scroll, 1)

        actions = QHBoxLayout()
        self.add_button = QPushButton("+ Ajouter")
        self.add_button.clicked.connect(self.add_color)
        reset = QPushButton("Réinitialiser")
        reset.clicked.connect(lambda: self.set_colors(DEFAULT_PALETTE))
        actions.addWidget(self.add_button)
        actions.addWidget(reset)
        left.addLayout(actions)

        count_row = QHBoxLayout()
        count_row.addWidget(QLabel("Couleurs à extraire :"))
        self.extract_count = QSpinBox()
        self.extract_count.setRange(2, MAX_COLORS)
        self.extract_count.setValue(len(self.colors))
        count_row.addWidget(self.extract_count)
        count_row.addStretch()
        left.addLayout(count_row)
        from_original = QPushButton("Extraire depuis l'original")
        from_original.setEnabled(original is not None)
        from_original.clicked.connect(lambda: self.extract_from(self.original))
        left.addWidget(from_original)
        from_result = QPushButton("Extraire depuis le résultat")
        from_result.setEnabled(result is not None)
        from_result.setToolTip("Disponible lorsque le rendu actuel est prêt.")
        from_result.clicked.connect(lambda: self.extract_from(self.result))
        left.addWidget(from_result)
        from_file = QPushButton("Importer une image de référence…")
        from_file.clicked.connect(self.import_reference)
        left.addWidget(from_file)

        right = QVBoxLayout()
        columns.addLayout(right, 2)
        right.addWidget(QLabel("Aperçu de la palette"))
        self.preview = QLabel("Importe une image pour visualiser le rendu.")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setWordWrap(True)
        self.preview.setMinimumSize(240, 180)
        self.preview.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.preview.setFrameShape(QFrame.StyledPanel)
        right.addWidget(self.preview, 1)
        note = QLabel("Aperçu rapide à résolution réduite. Le rendu principal et l'export utilisent la résolution source. Le bruit, le contraste et le vignettage peuvent modifier les nuances finales.")
        note.setWordWrap(True)
        right.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Appliquer")
        buttons.button(QDialogButtonBox.Cancel).setText("Annuler")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        self.rebuild()

    def set_colors(self, colors):
        self.colors = normalize_palette(colors)
        self.rebuild()

    def rebuild(self):
        while self.rows_layout.count():
            item = self.rows_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()
                item.widget().deleteLater()
        for index, (color, shades) in enumerate(zip(self.colors, shade_rows(self.colors, self.levels))):
            row = QWidget()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            swatch = QPushButton(color)
            swatch.setFixedWidth(92)
            rgb = QColor(color)
            fg = "#111111" if (0.299 * rgb.red() + 0.587 * rgb.green() + 0.114 * rgb.blue()) > 145 else "#FFFFFF"
            swatch.setStyleSheet(f"background-color: {color}; color: {fg}; border: 1px solid #777; padding: 5px;")
            swatch.setToolTip("Modifier cette couleur")
            swatch.clicked.connect(lambda _=False, i=index: self.edit_color(i))
            layout.addWidget(swatch)
            layout.addWidget(PaletteStrip(shades), 1)
            remove = QPushButton("×")
            remove.setFixedWidth(28)
            remove.setToolTip("Supprimer cette couleur")
            remove.setEnabled(len(self.colors) > 2)
            remove.clicked.connect(lambda _=False, i=index: self.remove_color(i))
            layout.addWidget(remove)
            self.rows_layout.addWidget(row)
        actual = len(generated_palette(self.colors, self.levels))
        self.count_label.setText(f"{len(self.colors)} couleurs principales · {self.levels} niveaux · {actual} nuances distinctes")
        self.add_button.setEnabled(len(self.colors) < MAX_COLORS)
        if self.preview_source is not None:
            self.timer.start()

    def choose_color(self, initial):
        # Le dialogue Qt propose la saisie HEX et, selon la plateforme, la pipette.
        return QColorDialog.getColor(QColor(initial), self, "Choisir une couleur",
                                     QColorDialog.DontUseNativeDialog)

    def edit_color(self, index):
        picked = self.choose_color(self.colors[index])
        if not picked.isValid():
            return
        value = picked.name().upper()
        if value in self.colors and value != self.colors[index]:
            QMessageBox.information(self, "Palette", "Cette couleur existe déjà.")
            return
        colors = list(self.colors)
        colors[index] = value
        self.set_colors(colors)

    def add_color(self):
        if len(self.colors) >= MAX_COLORS:
            return
        picked = self.choose_color("#808080")
        if not picked.isValid():
            return
        value = picked.name().upper()
        if value in self.colors:
            QMessageBox.information(self, "Palette", "Cette couleur existe déjà.")
            return
        self.set_colors(self.colors + (value,))

    def remove_color(self, index):
        if len(self.colors) > 2:
            self.set_colors(tuple(c for i, c in enumerate(self.colors) if i != index))

    def extract_from(self, image):
        if image is None:
            return
        try:
            self.set_colors(extract_palette(image, self.extract_count.value()))
        except Exception as exc:
            QMessageBox.warning(self, "Extraction impossible", str(exc))

    def import_reference(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choisir une image de référence", reference_start_dir(self),
                                             "Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff);;Tous les fichiers (*)")
        if not path:
            return
        try:
            with Image.open(path) as image:
                image.load()
                self.extract_from(image)
                remember_reference_dir(self, path)
        except Exception as exc:
            QMessageBox.warning(self, "Image illisible", str(exc))

    def refresh_preview(self):
        if self.preview_source is None:
            return
        params = dict(self.parameters, posterize_enabled=True, poster_mode="palette",
                      poster_palette=self.colors)
        try:
            image = process_image(self.preview_source, params)
            self.preview_pixmap = QPixmap.fromImage(ImageQt(image))
            self.show_preview()
        except Exception as exc:
            self.preview_pixmap = None
            self.preview.setText("Aperçu impossible : " + str(exc))

    def show_preview(self):
        if self.preview_pixmap is not None:
            self.preview.setPixmap(self.preview_pixmap.scaled(
                self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "preview"):
            self.show_preview()


# Le nouvel éditeur modifie le RGB existant, sans inventer de palette.
from PySide6.QtWidgets import QGridLayout
from palette_matching import (
    RGB_ANCHORS, ANCHOR_NAMES, MAX_REFERENCE_COLORS,
    normalize_anchors, normalize_reference, extract_reference, remap_rgb, match_reference,
)
import numpy as np


class RGBPaletteDialog(QDialog):
    def __init__(self, anchors, reference, parameters, original=None, result=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Modifier les couleurs")
        self.resize(1060, 680)
        self.setMinimumSize(720, 470)
        self.anchors = normalize_anchors(anchors)
        self.reference = normalize_reference(reference)
        self.parameters = dict(parameters)
        self.result = result
        self.preview_source = original
        self.classic_preview = None
        self.preview_pixmap = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(180)
        self.timer.timeout.connect(self.refresh_preview)

        outer = QVBoxLayout(self)
        columns = QHBoxLayout()
        outer.addLayout(columns, 1)
        left = QVBoxLayout()
        columns.addLayout(left, 1)
        intro = QLabel("Le rendu RGB classique est conservé tant que tu ne modifies aucune couleur. Les 8 couleurs de base contrôlent automatiquement leurs nuances intermédiaires.")
        intro.setWordWrap(True)
        left.addWidget(intro)
        grid = QGridLayout()
        grid.setHorizontalSpacing(5)
        grid.setVerticalSpacing(4)
        self.anchor_buttons = []
        for i, (name, original_color) in enumerate(zip(ANCHOR_NAMES, RGB_ANCHORS)):
            label = QLabel(name)
            grid.addWidget(label, i, 0)
            source = PaletteStrip((original_color,))
            source.setFixedWidth(28)
            grid.addWidget(source, i, 1)
            grid.addWidget(QLabel("→"), i, 2)
            button = QPushButton()
            button.clicked.connect(lambda _=False, idx=i: self.edit_anchor(idx))
            grid.addWidget(button, i, 3)
            self.anchor_buttons.append(button)
        grid.setColumnStretch(3, 1)
        left.addLayout(grid)
        reset = QPushButton("Réinitialiser les 8 couleurs")
        reset.clicked.connect(self.reset_anchors)
        left.addWidget(reset)

        ref_title = QLabel("Palette de référence (facultative)")
        ref_title.setStyleSheet("font-weight: bold;")
        left.addWidget(ref_title)
        ref_info = QLabel("Le résultat utilise alors uniquement des couleurs extraites de la référence. Choisis de préférence une image déjà stylisée.")
        ref_info.setWordWrap(True)
        left.addWidget(ref_info)
        count = QHBoxLayout()
        count.addWidget(QLabel("Maximum à extraire :"))
        self.maximum = QSpinBox()
        self.maximum.setRange(8, MAX_REFERENCE_COLORS)
        self.maximum.setValue(128)
        count.addWidget(self.maximum)
        left.addLayout(count)
        import_button = QPushButton("Importer une image de référence…")
        import_button.clicked.connect(self.import_reference)
        left.addWidget(import_button)
        extract_button = QPushButton("Extraire du résultat affiché")
        extract_button.setEnabled(result is not None)
        extract_button.clicked.connect(lambda: self.extract_from(self.result))
        left.addWidget(extract_button)
        self.ref_label = QLabel()
        left.addWidget(self.ref_label)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumHeight(75)
        scroll.setMaximumHeight(148)
        swatches = QWidget()
        self.ref_grid = QGridLayout(swatches)
        self.ref_grid.setContentsMargins(2, 2, 2, 2)
        self.ref_grid.setSpacing(3)
        self.ref_grid.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        scroll.setWidget(swatches)
        left.addWidget(scroll, 1)
        self.clear_button = QPushButton("Retirer la référence")
        self.clear_button.clicked.connect(self.clear_reference)
        left.addWidget(self.clear_button)

        right = QVBoxLayout()
        columns.addLayout(right, 2)
        right.addWidget(QLabel("Aperçu de la correction"))
        self.preview = QLabel("Importe une image pour visualiser le rendu.")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setWordWrap(True)
        self.preview.setMinimumSize(240, 180)
        self.preview.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.preview.setFrameShape(QFrame.StyledPanel)
        right.addWidget(self.preview, 1)
        note = QLabel("L’aperçu part du rendu RGB de l’image d’aperçu principale (jusqu’à 2048 px). La référence impose les couleurs de sortie, mais ne reconnaît pas les objets ou matériaux.")
        note.setWordWrap(True)
        right.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Appliquer")
        buttons.button(QDialogButtonBox.Cancel).setText("Annuler")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        self.refresh_controls()

    def color_style(self, color):
        rgb = QColor(color)
        fg = "#111111" if (0.299 * rgb.red() + 0.587 * rgb.green() + 0.114 * rgb.blue()) > 145 else "#FFFFFF"
        return f"background-color: {color}; color: {fg}; border: 1px solid #777; padding: 3px;"

    def refresh_controls(self):
        for button, color in zip(self.anchor_buttons, self.anchors):
            button.setText(color)
            button.setStyleSheet(self.color_style(color))
        while self.ref_grid.count():
            item = self.ref_grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        for i, color in enumerate(self.reference):
            button = QPushButton()
            button.setFixedSize(23, 23)
            button.setStyleSheet(self.color_style(color))
            button.setToolTip(color + " — cliquer pour modifier")
            button.setAccessibleName(color)
            button.clicked.connect(lambda _=False, idx=i: self.edit_reference(idx))
            self.ref_grid.addWidget(button, i // 10, i % 10)
        self.ref_label.setText(f"{len(self.reference)} couleurs de référence" if self.reference else "Aucune référence active")
        self.clear_button.setEnabled(bool(self.reference))
        if self.preview_source is not None:
            self.timer.start()

    def choose(self, color):
        picked = QColorDialog.getColor(QColor(color), self, "Choisir une couleur",
                                      QColorDialog.DontUseNativeDialog)
        return picked.name().upper() if picked.isValid() else None

    def edit_anchor(self, index):
        picked = self.choose(self.anchors[index])
        if picked is not None:
            anchors = list(self.anchors)
            anchors[index] = picked
            self.anchors = tuple(anchors)
            self.refresh_controls()

    def reset_anchors(self):
        self.anchors = RGB_ANCHORS
        self.refresh_controls()

    def edit_reference(self, index):
        picked = self.choose(self.reference[index])
        if picked is not None:
            colors = list(self.reference)
            colors[index] = picked
            self.reference = normalize_reference(colors)
            self.refresh_controls()

    def clear_reference(self):
        self.reference = ()
        self.refresh_controls()

    def extract_from(self, image):
        if image is None:
            return
        try:
            self.reference = extract_reference(image, self.maximum.value())
            self.refresh_controls()
        except Exception as exc:
            QMessageBox.warning(self, "Extraction impossible", str(exc))

    def import_reference(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choisir une image déjà stylisée", reference_start_dir(self),
                                             "Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff);;Tous les fichiers (*)")
        if not path:
            return
        try:
            with Image.open(path) as image:
                image.load()
                self.extract_from(image)
                remember_reference_dir(self, path)
        except Exception as exc:
            QMessageBox.warning(self, "Image illisible", str(exc))

    def refresh_preview(self):
        if self.preview_source is None:
            return
        try:
            # Appliquer le flou, le bloom et la postérisation AVANT la
            # réduction d'affichage : ne pas changer leur échelle avec le zoom.
            # Le rendu de base reste inchangé pendant l'édition de la palette.
            if self.classic_preview is None:
                pre_spatial = (self.parameters.get("spatial_enabled", False)
                               and self.parameters.get("spatial_stage") == "pre_posterize")
                params = dict(self.parameters, posterize_enabled=True, poster_mode="rgb", spatial_enabled=pre_spatial)
                classic = process_image(self.preview_source, params)
                classic.thumbnail((960, 720), Image.Resampling.NEAREST)
                self.classic_preview = np.asarray(classic)
            corrected = remap_rgb(self.classic_preview, self.anchors)
            corrected = match_reference(corrected, self.reference)
            if (self.parameters.get("spatial_enabled", False)
                    and self.parameters.get("spatial_stage", "post_style") != "pre_posterize"):
                corrected = harmonize_from_file(corrected, self.parameters.get("spatial_reference_path", ""),
                                                 self.parameters.get("spatial_strength", 75),
                                                 self.parameters.get("spatial_light", 0))
            image = Image.fromarray(corrected)
            self.preview_pixmap = QPixmap.fromImage(ImageQt(image))
            self.show_preview()
        except Exception as exc:
            self.preview_pixmap = None
            self.preview.setText("Aperçu impossible : " + str(exc))

    def show_preview(self):
        if self.preview_pixmap is not None:
            self.preview.setPixmap(self.preview_pixmap.scaled(
                self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "preview"):
            self.show_preview()
