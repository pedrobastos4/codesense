type Item = { price: number; quantity: number };

// Cópia do cálculo de pedidos
export function summarizeInvoices(items: Item[]) {
  const summary = { count: 0, total: 0, largest: 0, smallest: Infinity };
  for (const item of items) {
    const value = item.price * item.quantity;
    summary.count += item.quantity;
    summary.total += value;
    if (value > summary.largest) {
      summary.largest = value;
    }
    if (value < summary.smallest) {
      summary.smallest = value;
    }
  }
  return summary;
}
