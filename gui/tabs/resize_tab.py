from pathlib import Path

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QProgressBar, QPushButton, QSlider, QSpinBox, QVBoxLayout, QWidget,
)

from app.models import IMAGE_EXTS
from app.services.image_resize_service import OUTPUT_FORMATS
from app.services.naming_service import ImageRenameService
from gui.workers import ResizeWorker


class ResizeTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._files = []
        self._worker = None
        self._rename_service = ImageRenameService()
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setSpacing(10)
        root.setContentsMargins(12, 12, 12, 12)

        src_grp = QGroupBox("Source Images")
        src_l = QVBoxLayout(src_grp)
        folder_row = QHBoxLayout()
        self.folder_edit = QLineEdit()
        self.folder_edit.setPlaceholderText("Folder containing downloaded images…")
        self.folder_edit.setReadOnly(True)
        folder_btn = QPushButton("Browse")
        folder_btn.setFixedWidth(80)
        folder_btn.clicked.connect(self._browse_src)
        folder_row.addWidget(QLabel("Folder:"))
        folder_row.addWidget(self.folder_edit)
        folder_row.addWidget(folder_btn)
        self.file_count_lbl = QLabel("No folder selected")
        self.file_count_lbl.setStyleSheet("color:#aaa;")
        src_l.addLayout(folder_row)
        src_l.addWidget(self.file_count_lbl)
        root.addWidget(src_grp)

        rename_grp = QGroupBox("Rename Images (add prefix / suffix)")
        rn_l = QVBoxLayout(rename_grp)

        rename_row = QHBoxLayout()
        rename_row.addWidget(QLabel("Prefix:"))
        self.rename_prefix_edit = QLineEdit()
        self.rename_prefix_edit.setPlaceholderText("e.g. menu_")
        rename_row.addWidget(self.rename_prefix_edit)
        rename_row.addSpacing(20)
        rename_row.addWidget(QLabel("Suffix:"))
        self.rename_suffix_edit = QLineEdit()
        self.rename_suffix_edit.setPlaceholderText("e.g. _v2")
        rename_row.addWidget(self.rename_suffix_edit)

        self.rename_btn = QPushButton("✎  Rename Images in Folder")
        self.rename_btn.setStyleSheet(
            "background-color:#6A1B9A;color:white;font-weight:bold;padding:6px 18px;border-radius:4px;"
        )
        self.rename_btn.clicked.connect(self._rename_images)

        self.rename_info = QLabel("Select a folder above, then choose a prefix and/or suffix.")
        self.rename_info.setStyleSheet("color:#aaa; font-size:11px;")

        rn_l.addLayout(rename_row)
        rn_l.addWidget(self.rename_btn)
        rn_l.addWidget(self.rename_info)
        root.addWidget(rename_grp)

        settings_grp = QGroupBox("Resize Settings")
        sg_l = QVBoxLayout(settings_grp)

        dim_row = QHBoxLayout()
        dim_row.addWidget(QLabel("Width (px):"))
        self.w_spin = QSpinBox()
        self.w_spin.setRange(1, 8000)
        self.w_spin.setValue(800)
        dim_row.addWidget(self.w_spin)
        dim_row.addSpacing(20)
        dim_row.addWidget(QLabel("Height (px):"))
        self.h_spin = QSpinBox()
        self.h_spin.setRange(1, 8000)
        self.h_spin.setValue(800)
        dim_row.addWidget(self.h_spin)
        dim_row.addStretch()

        self.aspect_cb = QCheckBox("Keep aspect ratio (fit within W×H)")
        self.aspect_cb.setChecked(True)

        qual_row = QHBoxLayout()
        qual_row.addWidget(QLabel("JPEG Quality:"))
        self.qual_slider = QSlider(Qt.Horizontal)
        self.qual_slider.setRange(10, 100)
        self.qual_slider.setValue(90)
        self.qual_lbl = QLabel("90")
        self.qual_slider.valueChanged.connect(lambda v: self.qual_lbl.setText(str(v)))
        qual_row.addWidget(self.qual_slider)
        qual_row.addWidget(self.qual_lbl)

        format_row = QHBoxLayout()
        format_row.addWidget(QLabel("Output format:"))
        self.format_combo = QComboBox()
        self.format_combo.addItems(list(OUTPUT_FORMATS.keys()))
        self.format_combo.setToolTip(
            "Convert every image to this format. \"Same as source\" keeps each file's original format."
        )
        format_row.addWidget(self.format_combo)
        format_row.addStretch()

        preset_row = QHBoxLayout()
        preset_row.addWidget(QLabel("Presets:"))
        for label, w, h in [("Thumb 256", 256, 256), ("Web 800", 800, 800),
                             ("HD 1280", 1280, 1280), ("FHD 1920", 1920, 1920)]:
            btn = QPushButton(label)
            btn.setFixedWidth(100)
            btn.clicked.connect(lambda _, W=w, H=h: (self.w_spin.setValue(W), self.h_spin.setValue(H)))
            preset_row.addWidget(btn)
        preset_row.addStretch()

        out_opt_row = QHBoxLayout()
        self.overwrite_cb = QCheckBox("Overwrite originals")
        self.overwrite_cb.setChecked(True)
        self.suffix_edit = QLineEdit("_resized")
        self.suffix_edit.setFixedWidth(100)
        out_opt_row.addWidget(self.overwrite_cb)
        out_opt_row.addWidget(QLabel("  — or add suffix:"))
        out_opt_row.addWidget(self.suffix_edit)
        out_opt_row.addStretch()

        out_folder_row = QHBoxLayout()
        self.use_out_folder_cb = QCheckBox("Save resized images to a different folder")
        self.use_out_folder_cb.stateChanged.connect(self._toggle_out_folder)
        self.out_folder_edit = QLineEdit()
        self.out_folder_edit.setPlaceholderText("Select output folder…")
        self.out_folder_edit.setReadOnly(True)
        self.out_folder_edit.setEnabled(False)
        out_folder_browse = QPushButton("Browse")
        out_folder_browse.setFixedWidth(80)
        out_folder_browse.clicked.connect(self._browse_out_folder)
        out_folder_row.addWidget(self.use_out_folder_cb)
        out_folder_row.addWidget(self.out_folder_edit)
        out_folder_row.addWidget(out_folder_browse)

        sg_l.addLayout(dim_row)
        sg_l.addWidget(self.aspect_cb)
        sg_l.addLayout(qual_row)
        sg_l.addLayout(format_row)
        sg_l.addLayout(preset_row)
        sg_l.addLayout(out_opt_row)
        sg_l.addLayout(out_folder_row)
        root.addWidget(settings_grp)

        prog_grp = QGroupBox("Resize Progress")
        pg_l = QVBoxLayout(prog_grp)
        self.resize_bar = QProgressBar()
        self.resize_bar.setRange(0, 100)
        self.resize_bar.setValue(0)
        self.resize_bar.setFixedHeight(22)
        self.resize_bar.setStyleSheet("""
            QProgressBar { border:1px solid #555; border-radius:4px; background:#2a2a2a; font-weight:bold; }
            QProgressBar::chunk { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #2E7D32,stop:1 #66BB6A); border-radius:4px; }
        """)
        self.resize_lbl = QLabel("Idle")
        pg_l.addWidget(self.resize_bar)
        pg_l.addWidget(self.resize_lbl)
        root.addWidget(prog_grp)

        btn_row = QHBoxLayout()
        self.resize_btn = QPushButton("▶  Start Resize")
        self.cancel_btn = QPushButton("✖  Cancel")
        self.resize_btn.setStyleSheet("background-color:#2E7D32;color:white;font-weight:bold;padding:6px 18px;border-radius:4px;")
        self.cancel_btn.setStyleSheet("background-color:#B71C1C;color:white;font-weight:bold;padding:6px 18px;border-radius:4px;")
        self.cancel_btn.setEnabled(False)
        self.resize_btn.clicked.connect(self._start_resize)
        self.cancel_btn.clicked.connect(self._cancel_resize)
        btn_row.addWidget(self.resize_btn)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addStretch()
        root.addLayout(btn_row)
        root.addStretch()

    def _browse_src(self):
        path = QFileDialog.getExistingDirectory(self, "Select images folder")
        if path:
            self.folder_edit.setText(path)
            self._scan_folder(Path(path))

    def _scan_folder(self, folder):
        self._files = [f for f in folder.iterdir() if f.suffix.lower() in IMAGE_EXTS]
        self.file_count_lbl.setText(f"Found {len(self._files)} image(s)")

    def _rename_images(self):
        if not self.folder_edit.text().strip():
            QMessageBox.warning(self, "No folder", "Please select a source folder with images first.")
            return
        if not self._files:
            QMessageBox.warning(self, "No images", "No images found in the selected folder.")
            return

        prefix = self.rename_prefix_edit.text().strip()
        suffix = self.rename_suffix_edit.text().strip()
        if not prefix and not suffix:
            QMessageBox.warning(self, "Nothing to do", "Please enter a prefix and/or a suffix.")
            return

        results = self._rename_service.rename_batch(self._files, prefix=prefix, suffix=suffix)
        ok = sum(1 for r in results if r.success)
        failed = [r for r in results if not r.success]

        # Re-scan so the folder view (and subsequent resize) reflects the new names.
        self._scan_folder(Path(self.folder_edit.text().strip()))

        if failed:
            details = "\n".join(f"• {r.src.name}: {r.error}" for r in failed[:10])
            QMessageBox.warning(
                self, "Rename finished with errors",
                f"✓ {ok} renamed successfully.\n✗ {len(failed)} failed:\n{details}",
            )
            self.rename_info.setText(f"Renamed {ok}, {len(failed)} failed. See warning for details.")
        else:
            QMessageBox.information(self, "Rename Complete", f"✓ {ok} image(s) renamed successfully.")
            self.rename_info.setText(f"✓ {ok} image(s) renamed.")

    def _toggle_out_folder(self, state):
        self.out_folder_edit.setEnabled(bool(state))

    def _browse_out_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Select output folder")
        if path:
            self.out_folder_edit.setText(path)

    def _start_resize(self):
        if not self._files:
            QMessageBox.warning(self, "No images", "Please select a source folder with images.")
            return
        out_dir = None
        if self.use_out_folder_cb.isChecked():
            p = self.out_folder_edit.text().strip()
            if not p:
                QMessageBox.warning(self, "No output folder", "Please select an output folder.")
                return
            out_dir = Path(p)
            out_dir.mkdir(parents=True, exist_ok=True)

        output_format = OUTPUT_FORMATS.get(self.format_combo.currentText())

        self._worker = ResizeWorker(
            files=self._files, width=self.w_spin.value(), height=self.h_spin.value(),
            keep_aspect=self.aspect_cb.isChecked(), quality=self.qual_slider.value(),
            suffix=self.suffix_edit.text(), overwrite=self.overwrite_cb.isChecked(),
            out_dir=out_dir, output_format=output_format,
        )
        self._worker.progress.connect(self._on_resize_progress)
        self._worker.finished.connect(self._on_resize_done)
        self.resize_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.resize_bar.setValue(0)
        self._worker.start()

    def _cancel_resize(self):
        if self._worker:
            self._worker.cancel()

    @Slot(int, int, str)
    def _on_resize_progress(self, current, total, name):
        pct = int(current / total * 100) if total else 0
        self.resize_bar.setValue(pct)
        self.resize_lbl.setText(f"Processing {current}/{total}: {name}")

    @Slot(int, int, str)
    def _on_resize_done(self, ok, fail, msg):
        self.resize_bar.setValue(100)
        self.resize_lbl.setText(f"Done — {ok} resized, {fail} failed. {msg}")
        self.resize_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        QMessageBox.information(self, "Resize Complete", f"✓ {ok} images resized successfully.\n✗ {fail} failed.\n{msg}")
