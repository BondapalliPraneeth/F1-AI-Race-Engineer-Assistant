import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Landing from "./pages/Landing";
import Dashboard from "./pages/Dashboard";
import Sessions from "./pages/Sessions";
import Telemetry from "./pages/Telemetry";
import Compare from "./pages/Compare";
import Prediction from "./pages/Prediction";
import Strategy from "./pages/Strategy";
import WeatherPage from "./pages/WeatherPage";
import Engineer from "./pages/Engineer";
import Reports from "./pages/Reports";
import About from "./pages/About";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route element={<Layout />}>
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/sessions" element={<Sessions />} />
        <Route path="/telemetry" element={<Telemetry />} />
        <Route path="/compare" element={<Compare />} />
        <Route path="/prediction" element={<Prediction />} />
        <Route path="/strategy" element={<Strategy />} />
        <Route path="/weather" element={<WeatherPage />} />
        <Route path="/engineer" element={<Engineer />} />
        <Route path="/reports" element={<Reports />} />
        <Route path="/about" element={<About />} />
      </Route>
    </Routes>
  );
}
