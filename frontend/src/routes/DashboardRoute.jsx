import { useOutletContext } from "react-router";
import DashboardContent from "../components/DashboardContent";

export default function DashboardRoute() {
  const { onCloseInfoSheet, selectedStation, selectedUf } = useOutletContext();

  return (
    <DashboardContent
      onCloseInfoSheet={onCloseInfoSheet}
      selectedStation={selectedStation}
      selectedUf={selectedUf}
    />
  );
}
