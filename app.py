import pandas as pd
import streamlit as st
import threading
import plotly.express as px

# --- CORE LOGIC (Advanced Priority Scheduler Engine) ---

class Process:
    def __init__(self, pid, arrival_time, burst_time, priority):
        self.pid = str(pid)
        self.arrival_time = int(arrival_time)
        self.burst_time = int(burst_time)
        self.priority = int(priority)

        # Simulation Trackers
        self.remaining_time = self.burst_time
        self.first_response_time = -1
        self.waiting_time = 0
        self.turnaround_time = 0
        self.completion_time = 0

class PrioritySchedulerEngine:
    def __init__(self):
        self.processes = []
        self.lock = threading.Lock()

    def load_from_dataframe(self, df):
        with self.lock:
            self.processes = [] 
            for _, row in df.iterrows():
                process = Process(
                    pid=row["Job Id"], 
                    arrival_time=row["Arrival Time"],
                    burst_time=row["Burst time"],
                    priority=row["Resources"] 
                )
                self.processes.append(process)

    def run_non_preemptive(self):
        """Executes Standard Non-Preemptive Priority Scheduling"""
        # Sort entirely by priority (descending), then arrival time (ascending)
        self.processes.sort(key=lambda p: (-p.priority, p.arrival_time))
        
        current_time = 0
        timeline = []
        
        for p in self.processes:
            if current_time < p.arrival_time:
                # CPU is Idle
                timeline.append(("[IDLE / GAP]", current_time, p.arrival_time))
                current_time = p.arrival_time
            
            p.first_response_time = current_time
            timeline.append((p.pid, current_time, current_time + p.burst_time))
            
            current_time += p.burst_time
            p.completion_time = current_time
            p.turnaround_time = p.completion_time - p.arrival_time
            p.waiting_time = p.turnaround_time - p.burst_time
            p.remaining_time = 0
            
        return timeline

    def run_preemptive(self):
        """Executes Preemptive Priority (SRTF-style Priority) Scheduling"""
        if not self.processes:
            return []

        timeline = []
        current_time = 0
        completed = 0
        n = len(self.processes)
        
        last_allocated_pid = None
        block_start_time = 0
        
        # Keep running until all tasks drop their remaining execution frame down to zero
        while completed < n:
            # Filter all tasks that have landed up to the current clock cycle and are not finished
            available = [p for p in self.processes if p.arrival_time <= current_time and p.remaining_time > 0]
            
            if not available:
                # No tasks available -> CPU is idling
                if last_allocated_pid != "[IDLE / GAP]":
                    if last_allocated_pid is not None:
                        timeline.append((last_allocated_pid, block_start_time, current_time))
                    last_allocated_pid = "[IDLE / GAP]"
                    block_start_time = current_time
                current_time += 1
                continue
            
            # Select the process with the highest priority value
            # If priorities tie, select the one that arrived earliest
            current_process = min(available, key=lambda p: (-p.priority, p.arrival_time))
            
            # Track First Response Time
            if current_process.first_response_time == -1:
                current_process.first_response_time = current_time
                
            # If the CPU switched tasks, commit the previous execution block to the timeline
            if current_process.pid != last_allocated_pid:
                if last_allocated_pid is not None:
                    timeline.append((last_allocated_pid, block_start_time, current_time))
                last_allocated_pid = current_process.pid
                block_start_time = current_time
            
            # Tick the clock by 1 unit
            current_process.remaining_time -= 1
            current_time += 1
            
            # Check if this process just finished up
            if current_process.remaining_time == 0:
                completed += 1
                current_process.completion_time = current_time
                current_process.turnaround_time = current_process.completion_time - current_process.arrival_time
                current_process.waiting_time = current_process.turnaround_time - current_process.burst_time

        # Commit final remaining block to execution timeline map
        if last_allocated_pid is not None:
            timeline.append((last_allocated_pid, block_start_time, current_time))
            
        return timeline

    def get_results_df(self):
        with self.lock:
            data = []
            for p in self.processes:
                data.append({
                    "Job Id": p.pid,
                    "Arrival Time": p.arrival_time,
                    "Burst Time": p.burst_time,
                    "Resources (Priority)": p.priority,
                    "Response Time": p.first_response_time - p.arrival_time,
                    "Waiting Time": p.waiting_time,
                    "Turnaround Time": p.turnaround_time,
                    "Completion Time": p.completion_time
                })
            return pd.DataFrame(data)

# --- STREAMLIT UI INTERFACE ---

st.set_page_config(page_title="Dynamic Priority CPU Scheduler", layout="wide")

st.title("⚙️ Dynamic Priority CPU Scheduling Dashboard")
st.markdown("Simulate, toggle, and analyze Non-Preemptive vs Preemptive priority scheduling policies side-by-side.")

# 1. Selection Inputs Setup
col_mode, col_file = st.columns([1, 2])

with col_mode:
    st.subheader("🛠️ Strategy & Mode Selection")
    is_preemptive = st.toggle("🔄 Enable **Preemptive Mode**", value=False, 
                              help="When active, higher-priority arrivals will immediately interrupt executing jobs.")
    mode_label = "Preemptive" if is_preemptive else "Non-Preemptive"
    st.caption(f"Currently Simulating: **Priority ({mode_label})**")

with col_file:
    input_method = st.radio("Choose Data Input Route:", ("📝 Manual Interactive Matrix", "📁 Upload CSV Configuration File"), horizontal=True)

df = None

if input_method == "📁 Upload CSV Configuration File":
    with st.sidebar:
        st.header("CSV Field Blueprint")
        st.write("Ensure target schema aligns precisely:")
        st.code("Job Id\nArrival Time\nBurst time\nResources")
        sample_csv = "Job Id,Arrival Time,Burst time,Resources\nP1,0,8,2\nP2,1,4,4\nP3,2,2,6\nP4,3,1,3"
        st.download_button("📥 Grab Sample Dataset", data=sample_csv, file_name="priority_sample.csv", mime="text/csv")

    uploaded_file = st.file_uploader("Upload operational matrix", type=["csv"])
    if uploaded_file:
        try:
            raw_df = pd.read_csv(uploaded_file)
            required_cols = ["Job Id", "Arrival Time", "Burst time", "Resources"]
            if all(col in raw_df.columns for col in required_cols):
                df = raw_df
            else:
                st.error(f"Columns validation failed! Layout requires: {required_cols}")
        except Exception as e:
            st.error(f"Data conversion crash: {e}")
else:
    # Manual Input Data Layout Configuration
    default_data = {
        "Job Id": ["P1", "P2", "P3", "P4"],
        "Arrival Time": [0, 1, 2, 3],
        "Burst time": [8, 4, 2, 1],
        "Resources": [2, 4, 6, 3] # Lower priority vs Higher priority mix
    }
    df = st.data_editor(
        pd.DataFrame(default_data),
        num_rows="dynamic",
        use_container_width=True,
        column_config={
            "Job Id": st.column_config.TextColumn("Job ID", required=True),
            "Arrival Time": st.column_config.NumberColumn("Arrival Time (ms)", min_value=0, step=1, required=True),
            "Burst time": st.column_config.NumberColumn("Burst Time (ms)", min_value=1, step=1, required=True),
            "Resources": st.column_config.NumberColumn("Resources (Priority Vector)", step=1, required=True)
        }
    )

# --- EXECUTION AND VISUALIZATION ORCHESTRATION ---
if df is not None and not df.empty:
    try:
        # Load up processing state inside our algorithm engine
        scheduler = PrioritySchedulerEngine()
        scheduler.load_from_dataframe(df)
        
        # Core conditional branch executing selected scheduler paradigm
        if is_preemptive:
            raw_timeline = scheduler.run_preemptive()
        else:
            raw_timeline = scheduler.run_non_preemptive()
            
        results_df = scheduler.get_results_df()
        
        # Displaying current configuration matrix metrics
        io_col1, io_col2 = st.columns(2)
        with io_col1:
            st.subheader("📋 Queued Task Configurations")
            st.dataframe(df, use_container_width=True, hide_index=True)
        with io_col2:
            st.subheader("🚀 Calculation Analytics Sheet")
            st.dataframe(results_df, use_container_width=True, hide_index=True)
            
        st.markdown("---")
        
        # --- TIMELINE TIMING BUILDER ---
        st.subheader(f"⏳ CPU Execution Timeline ({mode_label} Mode Map)")
        
        timeline_records = []
        total_idle_duration = 0
        
        for task_id, start, end in raw_timeline:
            duration = end - start
            if task_id == "[IDLE / GAP]":
                total_idle_duration += duration
                
            timeline_records.append({
                "Context Unit": task_id,
                "Start Time": start,
                "Span Duration": duration,
                "End Time": end
            })
            
        viz_df = pd.DataFrame(timeline_records)
        max_time_axis = int(viz_df['End Time'].max()) if not viz_df.empty else 10
        
        # Draw horizontal segmented layout bars
        fig = px.bar(
            viz_df,
            x="Span Duration",
            y=px.Constant("CPU Execution Track"),
            base="Start Time",
            orientation="h",
            color="Context Unit",
            text="Context Unit",
            color_discrete_map={"[IDLE / GAP]": "#CCCCCC"},
            labels={"Span Duration": "Chronological CPU Ticks (ms)", "y": ""},
        )
        
        fig.update_layout(
            xaxis_type='linear',
            xaxis=dict(tickmode='linear', tick0=0, dtick=max(1, max_time_axis // 12)),
            showlegend=True,
            height=250,
            margin=dict(l=10, r=10, t=30, b=20),
            legend_title_text="Job Allocation Key",
            yaxis_visible=False
        )
        
        fig.update_traces(
            textposition='inside',
            insidetextanchor='middle', # Valid, verified mapping attribute fix
            hovertemplate="<b>Task: %{customdata[0]}</b><br>Mounted CPU: %{base}ms<br>Evicted CPU: %{customdata[1]}ms<br>Segment Length: %{x}ms<extra></extra>",
            customdata=viz_df[['Context Unit', 'End Time']]
        )
        
        st.plotly_chart(fig, use_container_width=True)
        
        # --- STRATEGIC SCHEDULING KPI CARD BLOCK ---
        st.subheader("📊 System Efficiency Indicators")
        
        n = len(results_df)
        avg_rt = results_df["Response Time"].mean()
        avg_wt = results_df["Waiting Time"].mean()
        avg_tat = results_df["Turnaround Time"].mean()
        
        # System Utilization Math parsing
        total_time_span = max_time_axis
        active_cycles = total_time_span - total_idle_duration
        cpu_utilization = (active_cycles / total_time_span) * 100 if total_time_span > 0 else 0
        system_throughput = n / total_time_span if total_time_span > 0 else 0
        
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Avg Response (ART)", f"{avg_rt:.2f} ms")
        m2.metric("Avg Waiting (AWT)", f"{avg_wt:.2f} ms")
        m3.metric("Avg Turnaround (ATAT)", f"{avg_tat:.2f} ms")
        m4.metric("CPU Utilization", f"{cpu_utilization:.1f}%")
        m5.metric("Throughput Rate", f"{system_throughput:.3f} jobs/ms")
        
        # Quick descriptive insight callout to guide users on behavior variations
        if is_preemptive:
            st.success("💡 **Observation**: Notice how in preemptive mode, jobs with higher resources values can drop into the CPU and split longer running, lower priority tasks into multiple pieces.")
        else:
            st.info("💡 **Observation**: Notice how in non-preemptive mode, once a process gets control of the CPU, it runs entirely to completion even if a high priority task shows up mid-run.")

    except Exception as e:
        st.error(f"Runtime UI Simulation Error: {e}")