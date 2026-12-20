import { Routes, Route, Navigate } from "react-router-dom";
import Layout from "./components/Layout";
import Home from "./pages/Home";
import Aircraft from "./pages/Aircraft";
import RoutesPage from "./pages/RoutesPage";
import Rotation from "./pages/Rotation";
import Circuit from "./pages/Circuit";
import Graph from "./pages/Graph";
import Validation from "./pages/Validation";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="aircraft" element={<Aircraft />} />
        <Route path="aircraft/:code" element={<Aircraft />} />
        <Route path="routes" element={<RoutesPage />} />
        <Route path="rotation" element={<Rotation />} />
        <Route path="circuit" element={<Circuit />} />
        <Route path="graph" element={<Graph />} />
        <Route path="validation" element={<Validation />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
