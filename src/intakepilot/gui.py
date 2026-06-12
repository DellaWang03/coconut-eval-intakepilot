from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path

from .planner import (
    STATUSES,
    IntakeRecord,
    build_archive_plan,
    execute_plan,
    filter_records,
    scan_inbox,
    summarize_by_client,
    write_manifest,
)


class IntakePilotApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("IntakePilot — Archive Planner")
        self.geometry("1200x650")

        self._records: list[IntakeRecord] = []
        self._filtered: list[IntakeRecord] = []

        self._build_left_panel()
        self._build_center_panel()
        self._build_right_panel()

    # ─── Left Panel ─────────────────────────────────────────────────────

    def _build_left_panel(self) -> None:
        frame = ttk.LabelFrame(self, text="Settings", padding=8)
        frame.grid(row=0, column=0, sticky="ns", padx=4, pady=4)

        ttk.Label(frame, text="Inbox:").grid(row=0, column=0, sticky="w")
        self._inbox_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self._inbox_var, width=22).grid(row=0, column=1)
        ttk.Button(frame, text="…", width=3, command=self._browse_inbox).grid(row=0, column=2)

        ttk.Label(frame, text="Clients CSV:").grid(row=1, column=0, sticky="w")
        self._clients_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self._clients_var, width=22).grid(row=1, column=1)
        ttk.Button(frame, text="…", width=3, command=self._browse_clients).grid(row=1, column=2)

        ttk.Label(frame, text="Archive Dir:").grid(row=2, column=0, sticky="w")
        self._archive_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self._archive_var, width=22).grid(row=2, column=1)
        ttk.Button(frame, text="…", width=3, command=self._browse_archive).grid(row=2, column=2)

        ttk.Button(frame, text="Refresh", command=self._refresh).grid(
            row=3, column=0, columnspan=3, pady=(10, 5), sticky="ew"
        )

        ttk.Separator(frame, orient="horizontal").grid(row=4, column=0, columnspan=3, sticky="ew", pady=5)
        ttk.Label(frame, text="Filters").grid(row=5, column=0, columnspan=3)

        ttk.Label(frame, text="Client:").grid(row=6, column=0, sticky="w")
        self._filter_client = ttk.Combobox(frame, state="readonly", width=18)
        self._filter_client.grid(row=6, column=1, columnspan=2)

        ttk.Label(frame, text="Type:").grid(row=7, column=0, sticky="w")
        self._filter_type = ttk.Combobox(frame, state="readonly", width=18)
        self._filter_type.grid(row=7, column=1, columnspan=2)

        ttk.Label(frame, text="Status:").grid(row=8, column=0, sticky="w")
        self._filter_status = ttk.Combobox(frame, state="readonly", width=18)
        self._filter_status.grid(row=8, column=1, columnspan=2)

        ttk.Button(frame, text="Apply Filter", command=self._apply_filter).grid(
            row=9, column=0, columnspan=3, pady=(10, 2), sticky="ew"
        )

        ttk.Separator(frame, orient="horizontal").grid(row=10, column=0, columnspan=3, sticky="ew", pady=5)

        ttk.Button(frame, text="Dry Run", command=self._dry_run).grid(
            row=11, column=0, columnspan=3, sticky="ew", pady=2
        )
        ttk.Button(frame, text="Execute Archive", command=self._execute).grid(
            row=12, column=0, columnspan=3, sticky="ew", pady=2
        )
        ttk.Button(frame, text="Export Manifest CSV", command=self._export_manifest).grid(
            row=13, column=0, columnspan=3, sticky="ew", pady=2
        )

    # ─── Center Panel ───────────────────────────────────────────────────

    def _build_center_panel(self) -> None:
        frame = ttk.LabelFrame(self, text="File List", padding=4)
        frame.grid(row=0, column=1, sticky="nsew", padx=4, pady=4)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        cols = ("file", "client", "status", "target", "missing")
        self._tree = ttk.Treeview(frame, columns=cols, show="headings", selectmode="browse")
        self._tree.heading("file", text="File")
        self._tree.heading("client", text="Client")
        self._tree.heading("status", text="Status")
        self._tree.heading("target", text="Target Path")
        self._tree.heading("missing", text="Missing Fields")

        self._tree.column("file", width=200)
        self._tree.column("client", width=120)
        self._tree.column("status", width=100)
        self._tree.column("target", width=300)
        self._tree.column("missing", width=150)

        scroll = ttk.Scrollbar(frame, orient="vertical", command=self._tree.yview)
        self._tree.configure(yscrollcommand=scroll.set)
        self._tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self._tree.bind("<<TreeviewSelect>>", self._on_select)

    # ─── Right Panel ────────────────────────────────────────────────────

    def _build_right_panel(self) -> None:
        frame = ttk.LabelFrame(self, text="Summary / Details", padding=8)
        frame.grid(row=0, column=2, sticky="ns", padx=4, pady=4)

        self._summary_text = tk.Text(frame, width=32, height=18, state="disabled", wrap="word")
        self._summary_text.pack(fill="both", expand=True, pady=(0, 6))

        ttk.Label(frame, text="Selected File Details:").pack(anchor="w")
        self._detail_text = tk.Text(frame, width=32, height=14, state="disabled", wrap="word")
        self._detail_text.pack(fill="both", expand=True)

    # ─── Browsing ───────────────────────────────────────────────────────

    def _browse_inbox(self) -> None:
        path = filedialog.askdirectory(title="Select inbox folder")
        if path:
            self._inbox_var.set(path)

    def _browse_clients(self) -> None:
        path = filedialog.askopenfilename(title="Select clients CSV", filetypes=[("CSV", "*.csv")])
        if path:
            self._clients_var.set(path)

    def _browse_archive(self) -> None:
        path = filedialog.askdirectory(title="Select archive folder")
        if path:
            self._archive_var.set(path)

    # ─── Core Logic ─────────────────────────────────────────────────────

    def _refresh(self) -> None:
        inbox = self._inbox_var.get().strip()
        clients = self._clients_var.get().strip()
        archive = self._archive_var.get().strip() or None

        if not inbox or not clients:
            messagebox.showwarning("Missing paths", "Please set inbox and clients CSV paths.")
            return

        self._records = scan_inbox(inbox, clients, archive)

        clients_set = sorted({r.client_code for r in self._records if r.client_code})
        types_set = sorted({r.document_type for r in self._records if r.document_type})
        statuses_present = {r.status for r in self._records}
        statuses_set = [status for status in STATUSES if status in statuses_present]

        self._filter_client["values"] = [""] + clients_set
        self._filter_type["values"] = [""] + types_set
        self._filter_status["values"] = [""] + statuses_set
        self._filter_client.set("")
        self._filter_type.set("")
        self._filter_status.set("")

        self._apply_filter()
        self._update_summary()

    def _apply_filter(self) -> None:
        client = self._filter_client.get() or None
        doc_type = self._filter_type.get() or None
        status = self._filter_status.get() or None

        self._filtered = filter_records(self._records, client, doc_type, status)
        self._populate_tree(self._filtered)

    def _populate_tree(self, records: list[IntakeRecord]) -> None:
        self._tree.delete(*self._tree.get_children())
        for r in records:
            self._tree.insert(
                "",
                "end",
                values=(
                    r.path.name,
                    r.client_name or r.client_code or "—",
                    r.status,
                    str(r.target_path or "—"),
                    ", ".join(r.missing_fields) if r.missing_fields else "",
                ),
            )

    def _update_summary(self) -> None:
        summary = summarize_by_client(self._records)
        lines = ["Batch Summary", "=" * 28, ""]
        for row in summary:
            lines.append(f"{row['client_code']}:")
            lines.append(f"  total={row['total']}  ready={row['ready']}")
            lines.append(f"  conflict={row['conflict']}  expired={row['expired']}")
            lines.append(f"  unknown={row['unknown_client']}  bad={row['bad_name']}")
            lines.append("")

        self._summary_text.configure(state="normal")
        self._summary_text.delete("1.0", "end")
        self._summary_text.insert("1.0", "\n".join(lines))
        self._summary_text.configure(state="disabled")

    def _on_select(self, _event: object) -> None:
        selection = self._tree.selection()
        if not selection:
            return
        idx = self._tree.index(selection[0])
        if idx >= len(self._filtered):
            return
        record = self._filtered[idx]

        details = (
            f"File: {record.path.name}\n"
            f"Client: {record.client_name or '—'} ({record.client_code or '—'})\n"
            f"Date: {record.received_date or '—'}\n"
            f"Type: {record.document_type or '—'}\n"
            f"Status: {record.status}\n"
            f"Target: {record.target_path or '—'}\n"
            f"Missing: {', '.join(record.missing_fields) or 'None'}"
        )
        self._detail_text.configure(state="normal")
        self._detail_text.delete("1.0", "end")
        self._detail_text.insert("1.0", details)
        self._detail_text.configure(state="disabled")

    # ─── Actions ────────────────────────────────────────────────────────

    def _dry_run(self) -> None:
        plan = build_archive_plan(self._records)
        if not plan:
            messagebox.showinfo("Dry Run", "No files eligible for archiving.")
            return
        results = execute_plan(plan, dry_run=True)
        lines = [f"{r['result']}: {Path(r['source']).name} → {r['target']}" for r in results]
        messagebox.showinfo("Dry Run Results", "\n".join(lines))

    def _execute(self) -> None:
        plan = build_archive_plan(self._records)
        if not plan:
            messagebox.showinfo("Execute", "No files eligible for archiving.")
            return
        if not messagebox.askyesno("Confirm", f"Move {len(plan)} file(s) to archive?"):
            return
        results = execute_plan(plan, dry_run=False)
        moved = sum(1 for r in results if r["result"] == "moved")
        skipped = sum(1 for r in results if r["result"] == "skipped_conflict")
        messagebox.showinfo("Done", f"Moved: {moved}, Skipped (conflict): {skipped}")
        self._refresh()

    def _export_manifest(self) -> None:
        if not self._records:
            messagebox.showwarning("No data", "Refresh first to scan files.")
            return
        dest = filedialog.asksaveasfilename(
            title="Save manifest CSV",
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv")],
        )
        if dest:
            write_manifest(self._records, dest)
            messagebox.showinfo("Saved", f"Manifest written to:\n{dest}")


def run() -> None:
    app = IntakePilotApp()
    app.mainloop()
