const DAY = 86400000;
export const AS_OF = Date.parse("2026-12-05T09:00:00+01:00");
const TODAY = Date.parse("2026-12-05T00:00:00+01:00");
const role = (label, pages, line) => ({ label, pages, line });
export const roles = {
  super: role(
    "Super Admin",
    [
      "overview",
      "orders",
      "support",
      "marketing",
      "engineering",
      "finance",
      "team",
    ],
    "See what’s moving, what needs attention, and how the shop is doing.",
  ),
  support: role(
    "Customer Service",
    ["overview", "orders", "support"],
    "Keep an eye on open cases and orders that need a follow-up.",
  ),
  marketing: role(
    "Marketing",
    ["overview", "marketing"],
    "See which products are moving and how shoppers reach checkout.",
  ),
  technical: role(
    "Technical",
    ["overview", "engineering"],
    "See the latest demo incidents and which releases need a look.",
  ),
};
export const pages = {
  overview: ["Overview", "Studio overview", "grid"],
  orders: ["Orders", "Orders", "box"],
  support: ["Support", "Support queue", "chat"],
  marketing: ["Marketing", "Product & growth", "trend"],
  engineering: ["Engineering", "Engineering", "code"],
  finance: ["Finance", "Demo sales", "wallet"],
  team: ["Team", "Team workload", "team"],
};
const products = [
  "Arc Desk Lamp",
  "Sunday Ceramic Mug",
  "Studio Desk Mat",
  "Everyday Catchall",
];
const amounts = [72, 26, 44, 32];
const orders = Array.from({ length: 46 }, (_, i) => {
  const productIndex = i % products.length;
  const age = Math.floor(i * 0.63);
  const placed = TODAY - age * DAY + ((i % 5) + 1) * 3600000;
  const status =
    i % 13 === 8
      ? "Cancelled"
      : age > 6 && i % 7 !== 6
        ? "Delivered"
        : i % 3 === 0
          ? "Processing"
          : "In transit";
  return {
    id: "SS-" + (1046 - i),
    product: products[productIndex],
    placed,
    estimate: i % 11 === 7 ? null : placed + 4 * DAY,
    updated: Math.min(AS_OF, placed + (i % 4) * DAY),
    amount: amounts[productIndex] * ((i % 3) + 1),
    status,
  };
});
const tickets = [
  "Tracking page went blank",
  "Order hasn’t arrived",
  "Return window question",
  "Can’t add a lamp to my bag",
  "Update delivery notes",
  "Missing confirmation",
  "Product dimensions",
  "Checkout button disabled",
  "Find a past order",
  "Change delivery address",
  "Order arrived damaged",
  "Track replacement",
].map((subject, i) => ({
  id: "RA-" + (235 - i),
  subject,
  created: TODAY - Math.floor(i / 2) * DAY + 3600000,
  status: i > 5 ? "Closed" : i % 3 === 1 ? "In progress" : "Open",
  order: orders[i * 2].id,
  category: ["Website", "Order", "Returns", "Website"][i % 4],
}));
const ratings = [5, 5, 4, 5, 4, 5, null, 5, 4, 5, 4, null, 5, 3, 5, 4, 5].map(
  (score, i) => ({ score, closed: TODAY - DAY * (i % 13) + 3600000 }),
);
const incidents = [
  {
    id: "INC-021",
    title: "Tracking page render error",
    area: "Storefront",
    state: "Investigating",
    severity: "High",
    date: TODAY,
  },
  {
    id: "INC-020",
    title: "Delayed status sync",
    area: "Integrations",
    state: "Monitoring",
    severity: "Medium",
    date: TODAY - DAY,
  },
  {
    id: "INC-019",
    title: "Account link on mobile",
    area: "Storefront",
    state: "Resolved",
    severity: "Low",
    date: TODAY - 3 * DAY,
  },
  {
    id: "INC-018",
    title: "Ticket review validation",
    area: "Support",
    state: "Resolved",
    severity: "Low",
    date: TODAY - 5 * DAY,
  },
];
const metrics = {
  7: "Last 7 days",
  14: "Last 14 days",
  30: "Last 30 days",
};
export const periods = metrics;
export function canView(viewer, page) {
  return Boolean(
    Object.hasOwn(roles, viewer) && roles[viewer].pages.includes(page),
  );
}
export function getPage(pathname) {
  const match = /^\/staff(?:\/([^/]+))?\/?$/.exec(pathname);
  if (!match) return null;
  return match[1] || "overview";
}
export function getPeriod(key) {
  return Object.hasOwn(periods, key) ? key : "7";
}
const inRange = (value, start, end) => value >= start && value < end;
const isOpen = (x) => x.status !== "Closed";
export const isOverdue = (x) =>
  !["Cancelled", "Delivered"].includes(x.status) &&
  x.estimate !== null &&
  x.estimate < AS_OF;
const dayFormat = new Intl.DateTimeFormat("en-NG", {
  month: "short",
  day: "numeric",
  timeZone: "Africa/Lagos",
});
export const date = (value) =>
  value === null ? "No estimate" : dayFormat.format(value);
export const money = (value) =>
  new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(value);

export function dataFor(viewer, page, period, filter = "all") {
  if (!canView(viewer, page)) return { state: "denied" };
  const days = Number(getPeriod(period));
  const start = TODAY - (days - 1) * DAY;
  const end = TODAY + DAY;
  const selected = orders.filter((x) => inRange(x.placed, start, end));
  const activeTickets = tickets.filter(isOpen);
  const delayed = orders.filter(isOverdue);
  const scored = ratings.filter(
    (x) => x.score !== null && inRange(x.closed, start, end),
  );
  const rating = scored.length
    ? (scored.reduce((sum, row) => sum + row.score, 0) / scored.length).toFixed(
        1,
      )
    : null;
  const sumSales = (rows) =>
    rows
      .filter((x) => x.status !== "Cancelled")
      .reduce((sum, row) => sum + row.amount, 0);
  const sales = sumSales(selected);
  const validSales = selected.filter((x) => x.status !== "Cancelled");
  const rowsByProduct = products
    .map((product) => ({
      product,
      orders: validSales.filter((x) => x.product === product).length,
      sales: sumSales(validSales.filter((x) => x.product === product)),
    }))
    .sort((a, b) => b.sales - a.sales);
  const daily = (rows, value, time, mode = "count") =>
    Array.from({ length: days }, (_, i) => {
      const at = start + i * DAY;
      const group = rows.filter((x) => inRange(time(x), at, at + DAY));
      return {
        label: date(at),
        value:
          mode === "sum"
            ? group.reduce((sum, x) => sum + value(x), 0)
            : group.length,
      };
    });
  function orderRows(rows) {
    return rows.map((x) =>
      viewer === "super"
        ? x
        : {
            id: x.id,
            product: x.product,
            placed: x.placed,
            updated: x.updated,
            estimate: x.estimate,
            status: x.status,
          },
    );
  }
  const ticketRows = (rows) =>
    rows.map((x) => ({
      id: x.id,
      subject: x.subject,
      category: x.category,
      created: x.created,
      order: x.order,
      status: x.status,
    }));
  const card = (label, value, note, icon, to, quick = "all") => ({
    label,
    value,
    note,
    icon,
    to,
    quick,
  });
  if (page === "overview") {
    const range = date(start) + " – " + date(end - DAY) + " · WAT";
    if (viewer === "super")
      return {
        state: "success",
        range,
        cards: [
          card(
            "Demo sales",
            money(sales),
            "Simulated · USD",
            "wallet",
            "finance",
          ),
          card(
            "Orders placed",
            selected.length,
            "In selected period",
            "box",
            "orders",
          ),
          card(
            "Overdue orders",
            delayed.length,
            "Need a follow-up now",
            "clock",
            "orders",
            "overdue",
          ),
          card(
            "Open tickets",
            activeTickets.length,
            "Open or in progress now",
            "chat",
            "support",
            "open",
          ),
        ],
        trend: daily(
          validSales,
          (x) => x.amount,
          (x) => x.placed,
          "sum",
        ),
        trendTitle: "Demo sales",
        trendKind: "money",
        queueTitle: "Orders that need a look",
        queueType: "orders",
        queue: orderRows(delayed.slice(0, 4)),
        note: rating
          ? rating + " / 5 · " + scored.length + " rated chats"
          : "No ratings yet",
      };
    if (viewer === "support")
      return {
        state: "success",
        range,
        cards: [
          card(
            "Open tickets",
            activeTickets.length,
            "Open or in progress now",
            "chat",
            "support",
            "open",
          ),
          card(
            "Overdue orders",
            delayed.length,
            "Need a follow-up now",
            "clock",
            "orders",
            "overdue",
          ),
          card(
            "Tickets created",
            tickets.filter((x) => inRange(x.created, start, end)).length,
            "In selected period",
            "grid",
            "support",
          ),
          card(
            "Chat rating",
            rating ? rating + " / 5" : "—",
            scored.length + " rated chats",
            "star",
            "support",
          ),
        ],
        trend: daily(
          tickets,
          () => 1,
          (x) => x.created,
        ),
        trendTitle: "Tickets created",
        queueType: "support",
        queueTitle: "Open support queue",
        queue: ticketRows(activeTickets.slice(0, 4)),
        note: "Support cases only",
      };
    if (viewer === "marketing")
      return {
        state: "success",
        range,
        cards: [
          card(
            "Demo sales",
            money(sales),
            "Aggregate simulated sales",
            "wallet",
            "marketing",
          ),
          card(
            "Orders placed",
            selected.length,
            "Aggregate order count",
            "box",
            "marketing",
          ),
          card(
            "Best seller",
            rowsByProduct[0].product,
            rowsByProduct[0].orders + " orders in period",
            "trend",
            "marketing",
          ),
        ],
        trend: daily(
          validSales,
          (x) => x.amount,
          (x) => x.placed,
          "sum",
        ),
        trendTitle: "Aggregate demo sales",
        trendKind: "money",
        queueType: "marketing",
        queueTitle: "Products this period",
        queue: rowsByProduct,
        note: "Aggregate data only",
      };
    return {
      state: "success",
      range,
      cards: [
        card(
          "Active incidents",
          incidents.filter((x) => x.state !== "Resolved").length,
          "Investigating or monitoring",
          "code",
          "engineering",
        ),
        card(
          "Resolved incidents",
          incidents.filter(
            (x) => x.state === "Resolved" && inRange(x.date, start, end),
          ).length,
          "In selected period",
          "grid",
          "engineering",
        ),
        card(
          "High priority",
          incidents.filter(
            (x) => x.severity === "High" && x.state !== "Resolved",
          ).length,
          "Active right now",
          "clock",
          "engineering",
        ),
      ],
      trend: daily(
        incidents,
        () => 1,
        (x) => x.date,
      ),
      trendTitle: "Incidents reported",
      queueType: "engineering",
      queueTitle: "Incident watch",
      queue: incidents,
      note: "Demo incidents only",
    };
  }
  if (page === "orders")
    return {
      state: "success",
      rows: orderRows(filter === "overdue" ? delayed : selected),
      snapshot: filter === "overdue",
    };
  if (page === "support")
    return {
      state: "success",
      rows: ticketRows(
        filter === "open"
          ? activeTickets
          : filter === "closed"
            ? tickets.filter(
                (x) => !isOpen(x) && inRange(x.created, start, end),
              )
            : tickets.filter((x) => inRange(x.created, start, end)),
      ),
      snapshot: filter === "open",
    };
  if (page === "marketing") return { state: "success", rows: rowsByProduct };
  if (page === "engineering")
    return {
      state: "success",
      rows: incidents.filter((x) => inRange(x.date, start, end)),
    };
  if (page === "finance")
    return {
      state: "success",
      rows: rowsByProduct,
      sales,
      trend: daily(
        validSales,
        (x) => x.amount,
        (x) => x.placed,
        "sum",
      ),
    };
  return {
    state: "success",
    rows: [
      {
        group: "Customer Service",
        metric: "Active cases",
        value: activeTickets.length,
      },
      { group: "Fulfillment", metric: "Overdue orders", value: delayed.length },
      {
        group: "Technical",
        metric: "Open incidents",
        value: incidents.filter((x) => x.state !== "Resolved").length,
      },
    ],
    snapshot: true,
  };
}
