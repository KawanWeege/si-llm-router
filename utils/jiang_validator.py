import os
import re
import math
from typing import List, Dict, Tuple, Optional

JIANG_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "jiang100"))


def _list_instances() -> List[str]:
    if not os.path.isdir(JIANG_DIR):
        return []
    return sorted([f for f in os.listdir(JIANG_DIR) if f.lower().endswith(".txt")])


def _parse_jiang_file(path: str) -> Tuple[Dict[int, Dict], List[Dict]]:
    """
    Parse a Jiang HVRPTW instance file.

    Returns:
      customers: dict[id] -> {x, y, demand, ready, due, service}
      vehicle_types: list of dicts in file order with keys:
         {count, capacity, return_time, fixed_cost, variable_cost}
    """
    customers: Dict[int, Dict] = {}
    vehicle_types: List[Dict] = []

    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
        lines = [ln.rstrip() for ln in fh]

    section = None
    in_vehicle_table = False

    for ln in lines:
        s = ln.strip()
        if not s:
            continue

        # Section headers
        if s.upper().startswith("VEHICLE"):
            section = "VEHICLE"
            in_vehicle_table = False
            continue
        if s.upper().startswith("CUSTOMER"):
            section = "CUSTOMER"
            continue

        if section == "VEHICLE":
            # Identify header row, then parse subsequent numeric rows
            if not in_vehicle_table:
                # Expect header like:
                # NUMBER CAPACITY RETURN TIME FIXED COST VARIABLE COST
                in_vehicle_table = True
                continue
            # Parse numeric row (5 values expected)
            nums = re.findall(r"[-+]?\d*\.?\d+", s)
            if len(nums) >= 5:
                count = int(float(nums[0]))
                capacity = int(float(nums[1]))
                return_time = float(nums[2])
                fixed_cost = float(nums[3])
                variable_cost = float(nums[4])
                vehicle_types.append({
                    "count": count,
                    "capacity": capacity,
                    "return_time": return_time,
                    "fixed_cost": fixed_cost,
                    "variable_cost": variable_cost
                })

        elif section == "CUSTOMER":
            # Expect: id x y demand ready due service
            nums = re.findall(r"[-+]?\d*\.?\d+", s)
            if len(nums) >= 7:
                cid = int(float(nums[0]))
                x = float(nums[1])
                y = float(nums[2])
                demand = int(float(nums[3]))
                ready = float(nums[4])
                due = float(nums[5])
                service = float(nums[6])
                customers[cid] = {
                    "id": cid,
                    "x": x,
                    "y": y,
                    "demand": demand,
                    "ready": ready,
                    "due": due,
                    "service": service,
                }

    if 0 not in customers:
        raise ValueError("Depot (0) not found in customers.")
    if not vehicle_types:
        raise ValueError("No vehicle types found in VEHICLE section.")

    return customers, vehicle_types


def _euclidean(a: Dict, b: Dict) -> float:
    return math.hypot(a["x"] - b["x"], a["y"] - b["y"])


def _prompt_instance_choice(instances: List[str]) -> Optional[str]:
    print("Available Jiang HVRPTW instances:")
    for i, fn in enumerate(instances, 1):
        print(f"{i:3d}. {fn}")
    choice = input("Enter number or filename of instance to use: ").strip()
    if not choice:
        return None
    if choice.isdigit():
        idx = int(choice) - 1
        if 0 <= idx < len(instances):
            return os.path.join(JIANG_DIR, instances[idx])
        print("Invalid index.")
        return None
    # assume filename
    path = os.path.join(JIANG_DIR, choice)
    if os.path.exists(path):
        return path
    print("File not found.")
    return None


def _prompt_solution_lines() -> List[str]:
    print("Enter the solution routes, one route per line.")
    print("Format: <vehicle_type_index> <0 depot> <customer ...> <0 depot>")
    print("Example: 0 0 5 12 9 0")
    print("When finished, enter a blank line.")
    lines: List[str] = []
    while True:
        ln = input().strip()
        if ln == "":
            break
        lines.append(ln)
    return lines


def _parse_routes(lines: List[str]) -> List[Dict]:
    """
    Each line: first int = vehicle type index (0-based), remaining ints = node sequence (include depot 0s).
    Returns list of {type_idx: int, nodes: List[int]}
    """
    routes = []
    for ln in lines:
        parts = re.findall(r"-?\d+", ln)
        if len(parts) < 3:
            # Need at least type + 0 ... 0
            continue
        type_idx = int(parts[0])
        nodes = [int(p) for p in parts[1:]]
        routes.append({"type_idx": type_idx, "nodes": nodes})
    return routes


def validate_solution(customers: Dict[int, Dict], vehicle_types: List[Dict], routes: List[Dict]) -> Tuple[bool, List[str], float, float, List[Dict]]:
    """
    Validate capacity, time windows (start_service ≤ due), depot closing, return time, fleet availability,
    and customer coverage. Also compute per-route and total costs.

    Returns: (is_valid, messages, total_distance, total_cost, route_details)
    route_details: [{route_num, vehicle_type, distance, fixed_cost, variable_cost, total_cost}]
    """
    messages: List[str] = []
    total_distance = 0.0
    total_cost = 0.0
    depot = customers[0]
    route_details: List[Dict] = []

    # Track fleet usage per type
    used_count = [0] * len(vehicle_types)

    # Track customer coverage
    visited: List[int] = []

    for r_idx, r in enumerate(routes, 1):
        type_idx = r["type_idx"]
        if not (0 <= type_idx < len(vehicle_types)):
            messages.append(f"Route {r_idx}: invalid vehicle type index {type_idx}.")
            continue
        vtype = vehicle_types[type_idx]
        used_count[type_idx] += 1

        nodes = r["nodes"]
        if len(nodes) < 2:
            messages.append(f"Route {r_idx}: too short (must start and end at depot).")
            continue
        if nodes[0] != 0 or nodes[-1] != 0:
            messages.append(f"Route {r_idx}: must start and end at depot (0).")

        # Capacity
        load = 0
        for nid in nodes:
            if nid == 0:
                continue
            if nid not in customers:
                messages.append(f"Route {r_idx}: unknown node id {nid}.")
                continue
            load += customers[nid]["demand"]
            visited.append(nid)
        if load > vtype["capacity"]:
            messages.append(f"Route {r_idx}: capacity exceeded ({load} > {vtype['capacity']}) for type {type_idx}.")

        # Time simulation along the route (start at depot.ready, check depot due at return)
        time = max(0.0, depot.get("ready", 0.0))
        route_dist = 0.0
        prev = depot

        for pos in range(1, len(nodes)):
            nid = nodes[pos]
            if nid not in customers:
                # unknown nodes already reported
                continue
            curr = customers[nid]
            dist = _euclidean(prev, curr)
            route_dist += dist
            arrival = time + dist

            if nid == 0:
                # Return to depot: must return by vehicle return_time and depot due (if present)
                if arrival > vtype["return_time"]:
                    messages.append(
                        f"Route {r_idx}: return time {arrival:.1f} exceeds vehicle type {type_idx} limit {vtype['return_time']:.1f}."
                    )
                depot_due = depot.get("due", None)
                if depot_due is not None and arrival > depot_due:
                    messages.append(
                        f"Route {r_idx}: arrives at depot {arrival:.1f} after depot closing {depot_due:.1f}."
                    )
                time = arrival  # no service at depot in HVRPTW
            else:
                # Customer TW: start of service must be within TW
                start_service = max(arrival, curr["ready"])
                if start_service > curr["due"]:
                    messages.append(
                        f"Route {r_idx}: TW violated at customer {nid} (start {start_service:.1f} > due {curr['due']:.1f})."
                    )
                time = start_service + curr["service"]

            prev = curr

        total_distance += route_dist
        fixed_cost = vtype["fixed_cost"]
        variable_cost_total = vtype["variable_cost"] * route_dist
        route_cost = fixed_cost + variable_cost_total
        total_cost += route_cost

        route_details.append({
            "route_num": r_idx,
            "vehicle_type": type_idx,
            "distance": route_dist,
            "fixed_cost": fixed_cost,
            "variable_cost": variable_cost_total,
            "total_cost": route_cost
        })

    # Fleet availability check
    for idx, cnt in enumerate(used_count):
        if cnt > vehicle_types[idx]["count"]:
            messages.append(
                f"Vehicle type {idx}: routes used {cnt} exceeds available fleet {vehicle_types[idx]['count']}."
            )

    # Customer coverage checks (each customer exactly once)
    all_customers = set(k for k in customers.keys() if k != 0)
    visited_set = set(visited)
    missing = sorted(list(all_customers - visited_set))
    duplicates = sorted({c for c in visited if visited.count(c) > 1})
    if missing:
        messages.append(f"Missing customers (not visited): {missing}")
    if duplicates:
        messages.append(f"Duplicated customers (visited more than once): {duplicates}")

    valid = len(messages) == 0
    return valid, messages, total_distance, total_cost, route_details


def main():
    instances = _list_instances()
    if not instances:
        print(f"No instances found in {JIANG_DIR}")
        return

    inst_path = _prompt_instance_choice(instances)
    if not inst_path:
        print("No instance selected. Exiting.")
        return

    try:
        customers, vehicle_types = _parse_jiang_file(inst_path)
    except Exception as e:
        print(f"Failed to parse instance: {e}")
        return

    print(f"Loaded instance: {os.path.basename(inst_path)}")
    print(f"Vehicle types: {len(vehicle_types)}")
    for i, vt in enumerate(vehicle_types):
        print(f"  Type {i}: count={vt['count']}, cap={vt['capacity']}, return={vt['return_time']}, "
              f"fixed={vt['fixed_cost']}, var={vt['variable_cost']}")

    lines = _prompt_solution_lines()
    routes = _parse_routes(lines)
    if not routes:
        print("No routes provided. Exiting.")
        return

    valid, messages, total_distance, total_cost, route_details = validate_solution(customers, vehicle_types, routes)

    print("\nValidation Results")
    print("=" * 80)
    print("\nRoute Details:")
    print("-" * 80)
    for detail in route_details:
        print(f"Route {detail['route_num']} (Vehicle Type {detail['vehicle_type']}):")
        print(f"  Distance:      {detail['distance']:>10.3f}")
        print(f"  Fixed Cost:    {detail['fixed_cost']:>10.3f}")
        print(f"  Variable Cost: {detail['variable_cost']:>10.3f}")
        print(f"  Total Cost:    {detail['total_cost']:>10.3f}")
        print()

    print("-" * 80)
    print(f"Total distance: {total_distance:.3f}")
    print(f"Total cost:     {total_cost:.3f}")
    print("=" * 80)

    if valid:
        print("\n✅ Solution: APPROVED")
    else:
        print("\n❌ Solution: REJECTED")
        print("\nViolations:")
        for m in messages:
            print(f"  - {m}")


if __name__ == "__main__":
    main()