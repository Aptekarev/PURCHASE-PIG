import tkinter as tk

root = tk.Tk()
lb = tk.Listbox(root)
lb.pack()
lb.insert(tk.END, "PO# 4218       | ")

display_items = ["PO# 4218       | Electronic components"]

po_dict = {}
for item in display_items:
    if "|" in item:
        pid = item.split('|')[0].replace("PO#", "").strip()
        po_dict[pid] = item

for i in range(lb.size()):
    curr = lb.get(i)
    if "|" in curr:
        pid = curr.split('|')[0].replace("PO#", "").strip()
        if pid in po_dict and curr != po_dict[pid]:
            print(f"Updating row {i}: {curr!r} -> {po_dict[pid]!r}")
            lb.delete(i)
            lb.insert(i, po_dict[pid])

print(f"Final lb contents: {[lb.get(i) for i in range(lb.size())]}")
