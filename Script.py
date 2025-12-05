import tkinter as tk
from tkinter import ttk
import random
import threading
from collections import Counter
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

# --- Dice Definitions ---
# Faces: 'B' = Brain, 'F' = Footsteps, 'S' = Shotgun
DIE_TYPES = {
    "Green": ["B", "B", "B", "F", "F", "S"],  # 3 Brains, 1 Shotgun
    "Yellow": ["B", "B", "F", "F", "S", "S"],  # 2 Brains, 2 Shotguns
    "Red": ["B", "F", "F", "S", "S", "S"],  # 1 Brain, 3 Shotguns
}

# The Standard Deck
INITIAL_CUP = ["Green"] * 6 + ["Yellow"] * 4 + ["Red"] * 3


class ZombieDiceApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Zombie Dice")
        self.root.geometry("1000x700")

        # Simulation State
        self.is_running = False
        self.results = Counter()
        self.total_sims_run = 0
        self.target_sims = 0
        self.lock = threading.Lock()

        # Layout
        self._setup_ui()

    def _setup_ui(self):
        # Control Panel
        control_frame = ttk.Frame(self.root, padding="10")
        control_frame.pack(side=tk.TOP, fill=tk.X)

        ttk.Label(control_frame, text="Number of Simulations:").pack(
            side=tk.LEFT, padx=5
        )

        self.sim_count_var = tk.StringVar(value="10000")
        self.entry_sims = ttk.Entry(
            control_frame, textvariable=self.sim_count_var, width=15
        )
        self.entry_sims.pack(side=tk.LEFT, padx=5)

        self.btn_run = ttk.Button(
            control_frame, text="Run", command=self.start_simulation
        )
        self.btn_run.pack(side=tk.LEFT, padx=5)

        self.lbl_status = ttk.Label(control_frame, text="Ready")
        self.lbl_status.pack(side=tk.LEFT, padx=20)

        # Plot Area
        self.fig, self.ax = plt.subplots(figsize=(10, 6), dpi=100)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.root)
        self.canvas.get_tk_widget().pack(
            side=tk.TOP, fill=tk.BOTH, expand=True, padx=10, pady=10
        )

        self.ax.set_title("Brains Before Death")
        self.ax.set_xlabel("Brains Collected")
        self.ax.set_ylabel("Frequency")

    def simulate_single_run(self):
        """
        Simulates one turn.
        Stops if:
        1. 3 Shotguns are accumulated (Failure).
        2. The cup is empty and hand is resolved (Success/End of resource).
        """
        cup = INITIAL_CUP.copy()
        random.shuffle(cup)

        brains = 0
        shotguns = 0
        hand_colors = []  # Colors of dice currently in hand to be rolled

        while shotguns < 3:
            # 1. Draw phase
            dice_needed = 3 - len(hand_colors)

            if dice_needed > 0:
                if not cup:
                    # Cup is empty.
                    # If we have no dice in hand, we are completely done.
                    if not hand_colors:
                        break
                    # If we have dice in hand (footsteps), we continue to roll them
                    # until they resolve or we die.
                else:
                    # Draw as many as possible up to dice_needed
                    draw_count = min(len(cup), dice_needed)
                    for _ in range(draw_count):
                        hand_colors.append(cup.pop())

            # 2. Roll phase
            # If we couldn't fill the hand and have nothing left to roll, break.
            if not hand_colors:
                break

            next_hand_colors = []

            for die_color in hand_colors:
                faces = DIE_TYPES[die_color]
                roll = random.choice(faces)

                if roll == "S":
                    shotguns += 1
                elif roll == "B":
                    brains += 1
                elif roll == "F":
                    # Keep for next roll
                    next_hand_colors.append(die_color)

            # Check death condition *after* the full roll (simultaneous resolution)
            if shotguns >= 3:
                break

            # Update hand for next iteration (only footsteps remain)
            hand_colors = next_hand_colors

        return brains

    def worker_thread(self):
        batch_size = 100
        # Update UI every 'batch_size' simulations to prevent freezing
        if self.target_sims > 10000:
            batch_size = 1000
        if self.target_sims > 100000:
            batch_size = 5000

        current_batch_results = []

        for i in range(self.target_sims):
            if not self.is_running:
                break

            res = self.simulate_single_run()
            current_batch_results.append(res)

            if len(current_batch_results) >= batch_size:
                with self.lock:
                    self.results.update(current_batch_results)
                    self.total_sims_run += len(current_batch_results)
                current_batch_results = []

        # Flush remaining
        if current_batch_results:
            with self.lock:
                self.results.update(current_batch_results)
                self.total_sims_run += len(current_batch_results)

        self.is_running = False
        self.root.after(0, self.final_update)

    def update_plot_loop(self):
        if not self.is_running and self.total_sims_run >= self.target_sims:
            return

        with self.lock:
            # Copy data to minimize lock time
            data = dict(self.results)
            count = self.total_sims_run

        if data:
            self._draw_chart(data)
            self.lbl_status.config(
                text=f"Simulations: {count:,} / {self.target_sims:,}"
            )

        if self.is_running:
            # Schedule next update (e.g., 200ms)
            self.root.after(200, self.update_plot_loop)

    def final_update(self):
        self.btn_run.config(state=tk.NORMAL)
        self.lbl_status.config(text=f"Completed: {self.total_sims_run:,} simulations.")
        self._draw_chart(self.results)

    def _draw_chart(self, data):
        self.ax.clear()

        if not data:
            self.canvas.draw()
            return

        # Prepare Data
        x_vals = sorted(data.keys())
        y_vals = [data[x] for x in x_vals]

        # Plot
        bars = self.ax.bar(x_vals, y_vals, color="skyblue", edgecolor="navy")

        # Formatting
        self.ax.set_title(f"Brains Before Death (N={sum(y_vals):,})")
        self.ax.set_xlabel("Brains Scored")
        self.ax.set_ylabel("Count")

        # Set integer ticks for x-axis if range is small
        if x_vals:
            max_x = max(x_vals)
            if max_x < 30:
                self.ax.set_xticks(range(0, max_x + 1))

        # Add counts on top of bars
        # Optimization: Only show text if bars aren't too crowded
        if len(x_vals) < 40:
            for bar in bars:
                height = bar.get_height()
                self.ax.text(
                    bar.get_x() + bar.get_width() / 2.0,
                    height,
                    f"{int(height)}",
                    ha="center",
                    va="bottom",
                    fontsize=8,
                    rotation=90,
                )

        self.canvas.draw()

    def start_simulation(self):
        try:
            n = int(self.entry_sims.get().replace(",", ""))
        except ValueError:
            self.lbl_status.config(text="Invalid number entered.")
            return

        # Reset
        self.target_sims = n
        self.total_sims_run = 0
        self.results = Counter()
        self.is_running = True
        self.btn_run.config(state=tk.DISABLED)

        # Start Thread
        t = threading.Thread(target=self.worker_thread, daemon=True)
        t.start()

        # Start UI Update Loop
        self.update_plot_loop()


if __name__ == "__main__":
    root = tk.Tk()
    app = ZombieDiceApp(root)
    root.mainloop()
