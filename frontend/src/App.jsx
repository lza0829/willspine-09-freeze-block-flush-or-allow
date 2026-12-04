import React from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import Sessions from "./pages/Sessions";
import Attach from "./pages/Attach";
import Wills from "./pages/Wills";
import Offline from "./pages/Offline";
import Deliveries from "./pages/Deliveries";
import Receipts from "./pages/Receipts";
import Reconnect from "./pages/Reconnect";
import Half from "./pages/Half";
import Policy from "./pages/Policy";
import Devices from "./pages/Devices";
import Events from "./pages/Events";
import Verify from "./pages/Verify";

const links = [
  ["/", "会话簿"],
  ["/attach", "附着条"],
  ["/wills", "遗言格"],
  ["/offline", "离线槌"],
  ["/deliveries", "投递廊"],
  ["/receipts", "收条栏"],
  ["/reconnect", "重连口"],
  ["/half", "半投途"],
  ["/policy", "规钉页"],
  ["/devices", "端签页"],
  ["/events", "事件读"],
  ["/verify", "互证屏"],
];

export default function App() {
  return (
    <div className="shell">
      <aside className="rail">
        <div className="brand-row">
          <div className="brand-mark">遗</div>
          <div>
            <div className="brand-name">遗讯脊</div>
            <div className="brand-tag">WILL · SPINE</div>
          </div>
        </div>
        <div className="brand-sub">会话挂上遗言后，异常断开要投出去；重连时听规钉决定仍发还是作废，收条要跟会话册对得上。</div>
        {links.map(([to, label]) => (
          <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => (isActive ? "on" : "")}>
            {label}
          </NavLink>
        ))}
      </aside>
      <main className="main">
        <Routes>
          <Route path="/" element={<Sessions />} />
          <Route path="/attach" element={<Attach />} />
          <Route path="/wills" element={<Wills />} />
          <Route path="/offline" element={<Offline />} />
          <Route path="/deliveries" element={<Deliveries />} />
          <Route path="/receipts" element={<Receipts />} />
          <Route path="/reconnect" element={<Reconnect />} />
          <Route path="/half" element={<Half />} />
          <Route path="/policy" element={<Policy />} />
          <Route path="/devices" element={<Devices />} />
          <Route path="/events" element={<Events />} />
          <Route path="/verify" element={<Verify />} />
        </Routes>
      </main>
    </div>
  );
}
