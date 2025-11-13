import os
import re
import math
from datetime import datetime
from typing import List, Dict, Tuple, Optional

SOLomon_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "solomon100"))


def _list_instances() -> List[str]:
    if not os.path.isdir(SOLomon_DIR):
        return []
    return sorted([f for f in os.listdir(SOLomon_DIR) if f.lower().endswith(".txt")])


def _parse_solomon_file(path: str) -> Tuple[Dict[int, Dict], int, int]:
    """
    Parse a Solomon VRPTW instance file.
    Returns (customers_dict, vehicle_count, vehicle_capacity).
    customers_dict maps customer_id -> {x, y, demand, ready, due, service}
    """
    customers = {}
    vehicle_count = 0
    vehicle_capacity = 0

    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
        lines = [ln.rstrip() for ln in fh]

    section = None
    for ln in lines:
        ln_stripped = ln.strip()
        if not ln_stripped:
            continue
        if ln_stripped.upper().startswith("VEHICLE"):
            section = "VEHICLE"
            continue
        if ln_stripped.upper().startswith("CUSTOMER") or ln_stripped.upper().startswith("CUSTOMER"):
            section = "CUSTOMER"
            continue

        if section == "VEHICLE":
            # look for a line with two integers: number and capacity
            nums = re.findall(r"[-+]?\d+", ln)
            if len(nums) >= 2:
                vehicle_count = int(nums[0])
                vehicle_capacity = int(nums[1])
                section = None  # parsed
                continue

        if section == "CUSTOMER":
            # expect lines: id x y demand ready due service
            nums = re.findall(r"[-+]?\d+", ln)
            if len(nums) >= 7:
                cid = int(nums[0])
                x = float(nums[1])
                y = float(nums[2])
                demand = int(nums[3])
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

    # Ensure depot (0) exists
    if 0 not in customers:
        raise ValueError("Parsed instance does not contain depot with id 0")

    return customers, vehicle_count, vehicle_capacity


def _euclidean(a: Dict, b: Dict) -> float:
    return math.hypot(a["x"] - b["x"], a["y"] - b["y"])


def _prompt_instance_choice(instances: List[str]) -> Optional[str]:
    print("Available Solomon instances:")
    for i, fn in enumerate(instances, 1):
        print(f"{i:3d}. {fn}")
    choice = input("Enter number or filename of instance to use: ").strip()
    if not choice:
        return None
    if choice.isdigit():
        idx = int(choice) - 1
        if 0 <= idx < len(instances):
            return os.path.join(SOLomon_DIR, instances[idx])
        print("Invalid index.")
        return None
    # assume filename
    path = os.path.join(SOLomon_DIR, choice)
    if os.path.exists(path):
        return path
    print("File not found.")
    return None


def _prompt_solution_lines() -> List[str]:
    print("Enter the solution routes, one route per line.")
    print("Each route is a sequence of integers separated by spaces (include depot 0).")
    print("When finished, enter a blank line.")
    lines = []
    while True:
        ln = input().strip()
        if ln == "":
            break
        lines.append(ln)
    return lines


def _parse_routes(lines: List[str]) -> List[List[int]]:
    routes = []
    for ln in lines:
        parts = re.findall(r"-?\d+", ln)
        if not parts:
            continue
        route = [int(p) for p in parts]
        routes.append(route)
    return routes


def validate_solution(customers: Dict[int, Dict], vehicle_capacity: int, routes: List[List[int]]) -> Tuple[bool, List[str], float]:
    """
    Validate capacity and time window constraints.
    Returns (is_valid, messages, total_distance)
    """
    messages = []
    total_distance = 0.0
    visited = []
    depot = customers[0]

    for r_idx, route in enumerate(routes, 1):
        if len(route) < 2:
            messages.append(f"Route {r_idx}: too short (must start and end at depot).")
            continue
        if route[0] != 0 or route[-1] != 0:
            messages.append(f"Route {r_idx}: must start and end with depot (0).")
        # capacity
        load = 0
        for node in route:
            if node == 0:
                continue
            if node not in customers:
                messages.append(f"Route {r_idx}: unknown customer id {node}.")
                continue
            load += customers[node]["demand"]
            visited.append(node)
        if load > vehicle_capacity:
            messages.append(f"Route {r_idx}: capacity exceeded ({load} > {vehicle_capacity}).")
        # time windows
        time = depot["ready"]  # start at depot ready time (often 0)
        prev = depot
        for pos, node in enumerate(route[1:], 1):
            if node not in customers:
                continue
            curr = customers[node]
            dist = int(_euclidean(prev, curr))
            total_distance += dist
            arrival = time + dist
            if arrival < curr["ready"]:
                start_service = curr["ready"]
            else:
                start_service = arrival
            if start_service > curr["due"]:
                messages.append(f"Route {r_idx}: time window violated at customer {curr['id']} (arrival {arrival:.1f}, window [{curr['ready']:.1f}, {curr['due']:.1f}]).")
            time = start_service + curr["service"]
            prev = curr


    # check coverage: each customer (except 0) should be visited exactly once
    all_customers = set(k for k in customers.keys() if k != 0)
    visited_set = set(visited)
    missing = sorted(list(all_customers - visited_set))
    duplicated = sorted([c for c in visited if visited.count(c) > 1])
    duplicated_unique = sorted(set(duplicated))
    if missing:
        messages.append(f"Missing customers (not visited): {missing}")
    if duplicated_unique:
        messages.append(f"Duplicated visits for customers: {duplicated_unique}")

    valid = len(messages) == 0
    return valid, messages, total_distance


def main():
    instances = _list_instances()
    if not instances:
        print(f"No instances found in {SOLomon_DIR}")
        return

    inst_path = _prompt_instance_choice(instances)
    if not inst_path:
        print("No instance selected. Exiting.")
        return

    try:
        customers, vehicle_count, vehicle_capacity = _parse_solomon_file(inst_path)
    except Exception as e:
        print(f"Failed to parse instance: {e}")
        return

    print(f"Loaded instance: {os.path.basename(inst_path)}")
    print(f"Customers parsed: {len(customers)} (including depot 0)")
    print(f"Vehicles (declared): {vehicle_count}, capacity: {vehicle_capacity}")

    lines = _prompt_solution_lines()
    routes = _parse_routes(lines)
    if not routes:
        print("No routes provided. Exiting.")
        return

    valid, messages, total_distance = validate_solution(customers, vehicle_capacity, routes)

    print("\nValidation Results")
    print("------------------")
    print(f"Total distance: {total_distance:.3f}")
    if valid:
        print("Solution: APPROVED (no capacity or time-window violations detected and coverage OK).")
    else:
        print("Solution: REJECTED")
        for m in messages:
            print(f"- {m}")


if __name__ == "__main__":
    main()