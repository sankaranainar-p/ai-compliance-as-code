"""
harness/compile_paper.py — Automated LaTeX Manuscript Compilation & Verification Pipeline.

Responsibilities:
  1. Input Verification:
     - Confirms paper/main.tex, paper/macros.tex, paper/references.bib,
       all paper/sections/*.tex, and all paper/artifacts/*.tex exist.
  2. Compiler Discovery & Invocation:
     - Locates tectonic (preferred lightweight XeTeX engine with automatic package fetching)
       or fallback to latexmk / pdflatex.
     - Compiles paper/main.tex to produce paper/main.pdf.
  3. Binary PDF Validation:
     - Verifies existence and non-zero size.
     - Confirms %PDF- magic bytes.
     - Extracts document metadata (file size, PDF version, page count).
  4. Terminal Preview Hook:
     - Prints absolute path and command to view in macOS Preview (open paper/main.pdf).

Usage:
  python -m harness.compile_paper
  python harness/compile_paper.py [--outdir paper/]
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class ManuscriptCompiler:
    """Manages pre-flight verification, compilation, and output validation."""

    def __init__(self, project_root: Optional[Path] = None, outdir: Optional[Path] = None) -> None:
        self.project_root = (project_root or Path(__file__).resolve().parent.parent).resolve()
        self.paper_dir = self.project_root / "paper"
        self.main_tex = self.paper_dir / "main.tex"
        self.outdir = (outdir or self.paper_dir).resolve()
        self.output_pdf = self.outdir / "main.pdf"

    def verify_inputs(self) -> List[str]:
        """Verify that all source LaTeX sections, macros, references, and artifacts exist."""
        errors: List[str] = []

        # Core files
        required_files = [
            self.main_tex,
            self.paper_dir / "macros.tex",
            self.paper_dir / "references.bib",
        ]

        for req in required_files:
            if not req.is_file():
                errors.append(f"Missing required input file: {req}")
            elif req.stat().st_size == 0:
                errors.append(f"Required input file is empty (0 bytes): {req}")

        # Dynamically verify all inputs referenced in main.tex and its dependencies
        if self.main_tex.is_file():
            from harness.validate_paper import ManuscriptValidator
            validator = ManuscriptValidator(self.main_tex)
            val_errors = validator.validate()
            for err in val_errors:
                if "Missing \\input target" in err or "Missing \\includegraphics target" in err:
                    errors.append(err)

            for req in validator.ingested_files:
                if not req.is_file():
                    errors.append(f"Missing required input file: {req}")
                elif req.stat().st_size == 0:
                    errors.append(f"Required input file is empty (0 bytes): {req}")

        return errors

    def detect_compiler(self) -> Tuple[Optional[str], Optional[str]]:
        """Detect available TeX compiler in precedence order: tectonic > latexmk > pdflatex."""
        for compiler in ["tectonic", "latexmk", "pdflatex"]:
            path = shutil.which(compiler)
            if path:
                return compiler, path
        return None, None

    def compile(self) -> Dict[str, Any]:
        """Execute the compilation pipeline and return result summary."""
        result: Dict[str, Any] = {
            "success": False,
            "compiler": None,
            "output_pdf": str(self.output_pdf),
            "errors": [],
            "metadata": {},
        }

        # Step 1: Verify inputs
        input_errors = self.verify_inputs()
        if input_errors:
            result["errors"].extend(input_errors)
            return result

        # Step 2: Detect compiler
        compiler_name, compiler_path = self.detect_compiler()
        if not compiler_name:
            err = (
                "No TeX compiler detected on PATH (tectonic, latexmk, or pdflatex). "
                "Install tectonic via: brew install tectonic"
            )
            result["errors"].append(err)
            return result

        result["compiler"] = compiler_name
        self.outdir.mkdir(parents=True, exist_ok=True)

        # Step 3: Run compilation
        try:
            if compiler_name == "tectonic":
                cmd = [
                    compiler_path,
                    "-k",
                    "--outdir",
                    str(self.outdir),
                    str(self.main_tex),
                ]
                proc = subprocess.run(
                    cmd,
                    cwd=str(self.project_root),
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if proc.returncode != 0:
                    err_msg = proc.stderr.strip() or proc.stdout.strip()
                    result["errors"].append(f"Tectonic compilation failed (exit {proc.returncode}):\n{err_msg}")
                    return result

            elif compiler_name == "latexmk":
                cmd = [
                    compiler_path,
                    "-pdf",
                    f"-outdir={self.outdir}",
                    str(self.main_tex),
                ]
                proc = subprocess.run(
                    cmd,
                    cwd=str(self.project_root),
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if proc.returncode != 0:
                    err_msg = proc.stderr.strip() or proc.stdout.strip()
                    result["errors"].append(f"latexmk compilation failed (exit {proc.returncode}):\n{err_msg}")
                    return result

            elif compiler_name == "pdflatex":
                # Multi-pass pdflatex -> bibtex -> pdflatex x2
                for pass_num in range(1, 4):
                    cmd = [compiler_path, "-interaction=nonstopmode", f"-output-directory={self.outdir}", str(self.main_tex)]
                    proc = subprocess.run(cmd, cwd=str(self.project_root), capture_output=True, text=True)
                    if proc.returncode != 0 and pass_num == 3:
                        result["errors"].append(f"pdflatex pass {pass_num} failed:\n{proc.stderr}")
                        return result
                    if pass_num == 1:
                        bibtex_bin = shutil.which("bibtex")
                        if bibtex_bin:
                            aux_file = self.outdir / "main"
                            subprocess.run([bibtex_bin, str(aux_file)], cwd=str(self.project_root), capture_output=True)

        except Exception as e:
            result["errors"].append(f"Compilation invocation error: {e}")
            return result

        # Step 4: Validate binary output
        validation_errors, metadata = self.validate_pdf_output()
        if validation_errors:
            result["errors"].extend(validation_errors)
            return result

        result["success"] = True
        result["metadata"] = metadata
        return result

    def validate_pdf_output(self) -> Tuple[List[str], Dict[str, Any]]:
        """Assert binary output existence, magic bytes, size, and page count."""
        errors: List[str] = []
        metadata: Dict[str, Any] = {}

        if not self.output_pdf.is_file():
            errors.append(f"Generated PDF not found: {self.output_pdf}")
            return errors, metadata

        file_size = self.output_pdf.stat().st_size
        if file_size == 0:
            errors.append(f"Generated PDF is empty (0 bytes): {self.output_pdf}")
            return errors, metadata

        # Read binary header
        with open(self.output_pdf, "rb") as f:
            header = f.read(16)

        if not header.startswith(b"%PDF-"):
            errors.append(f"Invalid PDF header: expected %PDF-, found {header[:5]!r}")
            return errors, metadata

        version_match = re.match(r"^%PDF-(\d+\.\d+)", header.decode("latin1", errors="ignore"))
        pdf_version = version_match.group(1) if version_match else "unknown"

        # Determine page count
        page_count = self._extract_page_count()

        metadata = {
            "path": str(self.output_pdf),
            "file_size_bytes": file_size,
            "file_size_kib": round(file_size / 1024, 2),
            "pdf_version": pdf_version,
            "total_pages": page_count,
        }

        return errors, metadata

    def _extract_page_count(self) -> int:
        """Extract page count using macOS mdls or binary regex parsing."""
        # 1. macOS mdls query
        if shutil.which("mdls"):
            try:
                res = subprocess.run(
                    ["mdls", "-name", "kMDItemNumberOfPages", "-raw", str(self.output_pdf)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                output = res.stdout.strip()
                if output.isdigit():
                    return int(output)
            except Exception:
                pass

        # 2. Parse binary for /Count in /Pages dictionary
        try:
            data = self.output_pdf.read_bytes()
            m = re.search(rb"/Type\s*/Pages.*?/Count\s+(\d+)", data, re.DOTALL)
            if m:
                return int(m.group(1))
            # Fallback counting /Page objects
            page_objs = re.findall(rb"/Type\s*/Page\b", data)
            if page_objs:
                return len(page_objs)
        except Exception:
            pass

        return -1


def compile_paper(project_root: Optional[Path] = None, outdir: Optional[Path] = None) -> Dict[str, Any]:
    """Public helper function to compile the manuscript."""
    compiler = ManuscriptCompiler(project_root=project_root, outdir=outdir)
    return compiler.compile()


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entrypoint for paper compilation pipeline."""
    parser = argparse.ArgumentParser(description="Automated LaTeX Manuscript Compiler & Verifier.")
    parser.add_argument(
        "--outdir",
        default="paper",
        help="Output directory for generated PDF (default: paper)",
    )
    args = parser.parse_args(argv)

    compiler = ManuscriptCompiler(outdir=Path(args.outdir))
    print(f"\n=======================================================")
    print(f"  Automated LaTeX Manuscript Compiler & Verifier")
    print(f"=======================================================")
    print(f"Target Manuscript: {compiler.main_tex}")
    print(f"Output Directory : {compiler.outdir}")

    result = compiler.compile()

    if not result["success"]:
        print(f"\n[FAIL] Compilation pipeline failed with {len(result['errors'])} error(s):")
        for err in result["errors"]:
            print(f"  - {err}")
        return 1

    meta = result["metadata"]
    print(f"\n[PASS] Compilation succeeded!")
    print(f"  - Compiler Engine : {result['compiler']}")
    print(f"  - Output PDF      : {meta['path']}")
    print(f"  - File Size       : {meta['file_size_bytes']:,} bytes ({meta['file_size_kib']} KiB)")
    print(f"  - PDF Version     : {meta['pdf_version']}")
    print(f"  - Total Pages     : {meta['total_pages']}")
    print(f"\n-------------------------------------------------------")
    print(f"To preview the generated manuscript in macOS Preview:")
    print(f"  open {meta['path']}")
    print(f"-------------------------------------------------------\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
