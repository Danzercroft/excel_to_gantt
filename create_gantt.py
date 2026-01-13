import pandas as pd
import plotly.express as px
import sys
import holidays
from datetime import timedelta

def create_gantt_chart(file_path, sheet_name):
    print(f"Reading file: {file_path}, sheet: {sheet_name}")
    try:
        # Read excel with header on the second row (index 1) based on previous inspection
        df = pd.read_excel(file_path, sheet_name=sheet_name, header=1)
    except Exception as e:
        print(f"Error reading excel file: {e}")
        return

    # Clean up column names
    df.columns = df.columns.str.strip()
    print("Columns found:", df.columns.tolist())

    # Configuration
    col_level = 'Work item level'
    col_task = 'Description'
    col_team = 'Team'
    col_start = 'Start date'
    col_finish = 'End date'

    # Verify columns
    missing = [c for c in [col_level, col_task, col_team, col_start, col_finish] if c not in df.columns]
    if missing:
        print(f"Error: Missing columns: {missing}")
        # Fallback for 'Description' if it's named differently in other versions, but based on head() it is 'Description'
        return

    # Drop empty rows
    df = df.dropna(subset=[col_level])

    # Convert dates
    df[col_start] = pd.to_datetime(df[col_start], errors='coerce')
    df[col_finish] = pd.to_datetime(df[col_finish], errors='coerce')

    # Helper to parse WBS
    def get_level_parts(val):
        s = str(val).strip()
        return [int(p) for p in s.split('.') if p.isdigit()]

    # Identify Group Names from the full dataframe (before filtering)
    group_map = {}
    for idx, row in df.iterrows():
        parts = get_level_parts(row[col_level])
        if len(parts) == 1:
            group_id = parts[0]
            group_desc = str(row[col_task]).strip()
            # Use a unique key for grouping to avoid merging different groups with same description
            # We will clean up the label later in the plot
            group_map[group_id] = f"{group_id}###{group_desc}"

    # Filter valid rows for plotting
    df_plot = df.dropna(subset=[col_start, col_finish]).copy()
    
    if df_plot.empty:
        print("No valid data found (check Start/End date columns).")
        return

    # Assign Group to df_plot
    def assign_group(val):
        parts = get_level_parts(val)
        if parts:
            gid = parts[0]
            return group_map.get(gid, f"{gid}###Group {gid}")
        return "Other"

    df_plot['Group_Unique'] = df_plot[col_level].apply(assign_group)

    # Create unique label for Y-axis to ensure tasks are on separate lines
    # We use the WBS level as the unique ID for plotting
    df_plot['Y_ID'] = df_plot[col_level].astype(str)
    
    # Create the display label (Description only)
    df_plot['Y_Label'] = df_plot[col_task].astype(str)

    # Conditional Text on Bar: Only if level >= 2
    def get_bar_text(row):
        parts = get_level_parts(row[col_level])
        if len(parts) >= 2:
            return str(row[col_task])
        return ""
    
    df_plot['Bar_Text'] = df_plot.apply(get_bar_text, axis=1)

    print(f"Plotting {len(df_plot)} tasks...")

    # Determine Group Order (Top to Bottom) based on file order
    # We want the first group in the file to be at the top.
    sorted_group_names = df_plot['Group_Unique'].unique().tolist()
    
    # Collect Y_IDs in the correct order (Top to Bottom) based on file order
    sorted_y_ids = df_plot['Y_ID'].tolist()

    # Create Gantt
    # Note: Plotly draws Y-axis from Bottom to Top by default.
    # To have the first item at the Top, it must be the LAST item in the category list.
    # The user requested the order to be REVERSE of the file order.
    # So we want the First item in file to be at the Bottom of the chart.
    # This means we pass the list AS IS (First item at index 0 -> Bottom).
    
    fig = px.timeline(
        df_plot, 
        x_start=col_start, 
        x_end=col_finish, 
        y='Y_ID', 
        color=col_team, 
        facet_row='Group_Unique', # Grouping by unique key
        hover_data=[col_level, col_team, 'Group_Unique', col_start, col_finish],
        title="Gantt Chart",
        text='Bar_Text', # Show task name on bar (conditional)
        # Define explicit order for Groups and Tasks
        category_orders={
            'Group_Unique': sorted_group_names, # No reverse: Group 1 at Bottom
            'Y_ID': sorted_y_ids # No reverse: 1.1 at Bottom
        }
    )

    # Clean up Facet Labels (remove the ID prefix) and move to left
    def update_facet_annotation(a):
        clean_text = a.text.split("=")[-1].split("###")[-1]
        a.update(
            text=clean_text,
            x=-0.01, # Move to left
            xanchor='right',
            textangle=0
        )
    fig.for_each_annotation(update_facet_annotation)

    # Ensure Y-axis order matches our sorted dataframe within each facet
    # Hide Y-axis labels as requested
    fig.update_yaxes(
        matches=None, 
        title=None,
        showticklabels=False
    )
    
    # Show all dates on X axis
    fig.update_xaxes(
        dtick="D1", # One tick per day
        tickformat="%Y-%m-%d",
        tickangle=-45,
        title="Date"
    )

    # --- Highlight Weekends and Holidays ---
    min_date = df_plot[col_start].min()
    max_date = df_plot[col_finish].max()
    
    # Use Russian holidays
    ru_holidays = holidays.RU()
    shapes = []
    
    # Iterate through each day in the range
    if pd.notnull(min_date) and pd.notnull(max_date):
        current_date = min_date
        # Extend max_date slightly to cover the last day fully if needed, 
        # but usually tasks end at midnight of the next day or similar. 
        # Let's go day by day.
        while current_date <= max_date:
            # Check if weekend (Saturday=5, Sunday=6) or holiday
            is_weekend = current_date.weekday() >= 5
            is_holiday = current_date in ru_holidays
            
            if is_weekend or is_holiday:
                shapes.append(dict(
                    type="rect",
                    xref="x",
                    yref="paper",
                    x0=current_date,
                    y0=0,
                    x1=current_date + timedelta(days=1),
                    y1=1,
                    fillcolor="darkgray",
                    opacity=0.5,
                    layer="below",
                    line_width=0,
                ))
            current_date += timedelta(days=1)
    
    fig.update_layout(
        shapes=shapes,
        legend_title="Team",
        height=600 + (len(df_plot) * 30), # Adjust height based on number of tasks
        font=dict(size=10),
        bargap=0.2, # Add some gap between bars
        margin=dict(l=200) # Increase left margin for group labels
    )

    output_file = "gantt_chart.html"
    fig.write_html(output_file)
    print(f"Gantt chart saved to '{output_file}'")

if __name__ == "__main__":
    create_gantt_chart('wbs.xlsx', 'Календарный план')
