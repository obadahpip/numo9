// Y-03-T20: the running-timer card of the employee Home (the slot Y-03-T04 left): start / stop
// from Home, the elapsed time from the stored start timestamp.
import { TimerCard } from "./TimerCard";

export function HomeTimerCard() {
  return <TimerCard testID="home-timer" />;
}
