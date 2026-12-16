import math
import re
import pandas as pd
import numpy as np
import streamlit as st
import plotly.express as px
from PIL import Image

######################
# Initialize variables
######################
# background nutanix logo for diagrams
background_image = dict(source=Image.open("images/nutanix-x.png"), xref="paper", yref="paper", x=0.5, y=0.5, sizex=0.95, sizey=0.95, xanchor="center", yanchor="middle", opacity=0.04, layer="below", sizing="contain")

######################
# Custom Functions
######################
# Use local CSS
def local_css(file_name):
    with open(file_name) as f:
        return f.read()


def _normalize_col(col_name):
    c = str(col_name).replace('\n', ' ').strip()
    c = re.sub(r'\s*\(recommended\)', '', c, flags=re.IGNORECASE).strip()
    c = re.sub(r'\s+', ' ', c)

    aliases = {
        "Average": "Average %",
        "Peak": "Peak %",
        "Median": "Median %",
        "95th Percentile": "95th Percentile %",
        "Peak (%)": "Peak %",
        "Average (%)": "Average %",
        "Median (%)": "Median %",
        "95th Percentile (%)": "95th Percentile %",
    }
    return aliases.get(c, c)


def _parse_sheet(excel_file, sheet_name, required_cols):
    actual_sheet = next((s for s in excel_file.sheet_names if s.lower() == sheet_name.lower()), sheet_name)
    target_cols = set(required_cols)

    df_sheet = excel_file.parse(
        actual_sheet,
        usecols=lambda c: _normalize_col(c) in target_cols
    )
    df_sheet = df_sheet.rename(columns=lambda c: _normalize_col(c))
    df_sheet = df_sheet.loc[:, ~df_sheet.columns.duplicated()]

    missing = [c for c in required_cols if c not in df_sheet.columns]
    if missing:
        all_cols = list(excel_file.parse(actual_sheet, nrows=0).columns)
        raise ValueError(
            f"Im Reiter '{actual_sheet}' fehlen folgende Spalten: {missing}. "
            f"Gefundene Spalten in der Datei: {all_cols}"
        )

    return df_sheet


# Generate Dataframe from Excel and make neccessary adjustment for easy consumption later on
@st.cache_data
def get_data_from_excel(uploaded_file):

    df = pd.ExcelFile(uploaded_file, engine="openpyxl")

    # Columns to read from Excel file
    vInfo_cols_to_use = ["VM Name","Power State","Cluster Name","MOID"]
    vCPU_cols_to_use = ["VM Name","Power State","vCPUs","Peak %","Average %","Median %","95th Percentile %","Cluster Name","MOID"]
    vMemory_cols_to_use = ["VM Name", "Power State","Size (MiB)","Peak %","Average %","Median %","95th Percentile %","Cluster Name","MOID"]
    vHosts_cols_to_use = ["Cluster","CPUs","VMs","CPU Cores","CPU Speed","Cores per CPU","Memory Size","CPU Usage","Memory Usage"]
    vCluster_cols_to_use = ["Datacenter", "MOID","Cluster Name","CPU Usage %","Memory Usage %","95th Percentile Disk Throughput (KBps)","95th Percentile IOPS","95th Percentile Number of Reads","95th Percentile Number of Writes"]
    vPartition_cols_to_use = ["VM Name","Power State","Consumed (MiB)","Capacity (MiB)","Datacenter Name","Cluster Name", "Host Name", "MOID"]
    vmList_cols_to_use = ["VM Name","Power State","vCPUs","Memory (MiB)","Thin Provisioned","Capacity (MiB)","Consumed (MiB)","Guest OS","Cluster Name","Datacenter Name"]
    vDisk_cols_to_use = ["VM Name", "Capacity (MiB)", "Thin Provisioned", "Cluster Name", "MOID"]
    vSnapshot_cols_to_use = ["Size MiB (vmsn)", "Cluster Name", "MOID"]

    # Create df for each tab with only relevant columns
    df_vInfo = _parse_sheet(df, 'vInfo', vInfo_cols_to_use)
    df_vCPU = _parse_sheet(df, 'vCPU', vCPU_cols_to_use)
    df_vMemory = _parse_sheet(df, 'vMemory', vMemory_cols_to_use)
    df_vHosts = _parse_sheet(df, 'vHosts', vHosts_cols_to_use)
    df_vCluster = _parse_sheet(df, 'vCluster', vCluster_cols_to_use)
    df_vPartition = _parse_sheet(df, 'vPartition', vPartition_cols_to_use)
    df_vmList = _parse_sheet(df, 'vmList', vmList_cols_to_use)
    df_vDisk = _parse_sheet(df, 'vDisk', vDisk_cols_to_use)
    df_vSnapshot = _parse_sheet(df, 'vSnapshot', vSnapshot_cols_to_use)

    # Calculate from MiB to GiB & rename column
    df_vMemory["Size (MiB)"] = pd.to_numeric(df_vMemory["Size (MiB)"], errors="coerce") / 1024
    df_vMemory = df_vMemory.rename(columns={'Size (MiB)': 'Size (GiB)'})

    df_vPartition["Consumed (MiB)"] = pd.to_numeric(df_vPartition["Consumed (MiB)"], errors="coerce") / 1024
    df_vPartition["Capacity (MiB)"] = pd.to_numeric(df_vPartition["Capacity (MiB)"], errors="coerce") / 1024
    df_vPartition = df_vPartition.rename(columns={'Consumed (MiB)': 'Consumed (GiB)', 'Capacity (MiB)': 'Capacity (GiB)'})

    df_vmList["Memory (MiB)"] = pd.to_numeric(df_vmList["Memory (MiB)"], errors="coerce") / 1024
    df_vmList["Capacity (MiB)"] = pd.to_numeric(df_vmList["Capacity (MiB)"], errors="coerce") / 1024
    df_vmList["Consumed (MiB)"] = pd.to_numeric(df_vmList["Consumed (MiB)"], errors="coerce") / 1024
    df_vmList = df_vmList.rename(columns={'Memory (MiB)': 'Memory (GiB)', 'Capacity (MiB)': 'Capacity (GiB)', 'Consumed (MiB)': 'Consumed (GiB)'})

    df_vDisk["Capacity (MiB)"] = pd.to_numeric(df_vDisk["Capacity (MiB)"], errors="coerce") / 1024
    df_vDisk = df_vDisk.rename(columns={'Capacity (MiB)': 'Capacity (GiB)'})

    df_vSnapshot["Size MiB (vmsn)"] = pd.to_numeric(df_vSnapshot["Size MiB (vmsn)"], errors="coerce") / 1024
    df_vSnapshot = df_vSnapshot.rename(columns={'Size MiB (vmsn)': 'Size (GiB)'})

    # Add / Generate Total Columns from vCPU performance percentage data
    df_vCPU['vCPUs'] = pd.to_numeric(df_vCPU['vCPUs'], errors="coerce").fillna(0).astype(np.int16)
    for col_pct, col_num in [('Peak %', 'Peak #'), ('Average %', 'Average #'), ('Median %', 'Median #'), ('95th Percentile %', '95th Percentile #')]:
        df_vCPU[col_pct] = pd.to_numeric(df_vCPU[col_pct], errors="coerce").astype(np.float32)
        df_vCPU[col_num] = df_vCPU.apply(lambda row: get_vCPU_total_values(row, col_pct), axis=1).astype(np.int16)

    # Add / Generate Total Columns from vMemory performance percentage data
    df_vMemory['Size (GiB)'] = df_vMemory['Size (GiB)'].astype(np.float32)
    for col_pct, col_num in [('Peak %', 'Peak #'), ('Average %', 'Average #'), ('Median %', 'Median #'), ('95th Percentile %', '95th Percentile #')]:
        df_vMemory[col_pct] = pd.to_numeric(df_vMemory[col_pct], errors="coerce").astype(np.float32)
        df_vMemory[col_num] = df_vMemory.apply(lambda row: get_vMemory_total_values(row, col_pct), axis=1).astype(np.float32)

    df_vDisk['Capacity (GiB)'] = df_vDisk['Capacity (GiB)'].astype(np.float32)
    df_vSnapshot['Size (GiB)'] = df_vSnapshot['Size (GiB)'].astype(np.float32)

    # Add Cluster Name & MOID column to vHosts, drop column Cluster (as same as MOID)
    df_vHosts = pd.merge(df_vHosts, df_vCluster[['Cluster Name','MOID']], left_on='Cluster', right_on='MOID')
    df_vHosts = df_vHosts.drop('Cluster', axis=1)
    df_vCluster = df_vCluster.drop('MOID', axis=1)

    # Add Powerstate to vDisk
    df_vDisk = pd.merge(df_vDisk, df_vInfo[['Power State','MOID']], on='MOID')

    return df_vInfo, df_vCPU, df_vMemory, df_vHosts, df_vCluster, df_vPartition, df_vmList, df_vDisk, df_vSnapshot


# Generate vCPU Values for Peak, Median, Average & 95 Percentile
def get_vCPU_total_values(df_row, compare_value):
    if pd.isna(df_row[compare_value]):
        get_total_value = df_row['vCPUs']
    else:
        get_total_value = df_row['vCPUs'] * (df_row[compare_value]/100)* 1.2
        if(get_total_value) < 1:
            get_total_value = 1
        if(get_total_value) > df_row['vCPUs']:
            get_total_value = df_row['vCPUs']
    return np.ceil(get_total_value)


# Generate vMemory Values for Peak, Median, Average & 95 Percentile
def get_vMemory_total_values(df_row, compare_value):
    vMemory_row_value = df_row['Size (GiB)']
    vMemory_perf_value = df_row[compare_value]
    if pd.isna(vMemory_perf_value):
        get_total_value = vMemory_row_value
    else:
        get_total_value = vMemory_row_value * (vMemory_perf_value/100)* 1.2
        if np.less(get_total_value, 1):
            if np.less(vMemory_row_value, 1):
                get_total_value = vMemory_row_value
            else:
                get_total_value = 1
        elif np.greater(get_total_value, vMemory_row_value):
            get_total_value = vMemory_row_value
        else:
            get_total_value = np.ceil(get_total_value)
    return get_total_value


# Returns a value rounded up to a specific number of decimal places.
def round_decimals_up(number:float, decimals:int=2):
    if not isinstance(decimals, int):
        raise TypeError("decimal places must be an integer")
    elif decimals < 0:
        raise ValueError("decimal places has to be 0 or more")
    elif decimals == 0:
        return math.ceil(number)
    factor = 10 ** decimals
    return np.ceil(number * factor) / factor


# Generate vHost based CPU Information
def generate_CPU_infos(df_vHosts_filtered):
    total_ghz = (df_vHosts_filtered['CPU Cores'] * df_vHosts_filtered['CPU Speed']) / 1000
    consumed_ghz = (df_vHosts_filtered['CPU Cores'] * df_vHosts_filtered['CPU Speed'] * (df_vHosts_filtered['CPU Usage']/100)) / 1000
    cpu_percentage_temp = (consumed_ghz.sum() / total_ghz.sum() * 100) if total_ghz.sum() > 0 else 0
    cpu_percentage = [cpu_percentage_temp, max(0, (100-cpu_percentage_temp))]
    return round(total_ghz.sum(),2), round(consumed_ghz.sum(),2), cpu_percentage


# Generate vHost based Memory Information
def generate_Memory_infos(df_vHosts_filtered):
    total_memory = df_vHosts_filtered['Memory Size']
    consumed_memory = (df_vHosts_filtered['Memory Size'] * (df_vHosts_filtered['Memory Usage']/100))
    memory_percentage_temp = df_vHosts_filtered["Memory Usage"].mean()
    memory_percentage = [memory_percentage_temp, max(0, (100-memory_percentage_temp))]
    return round(total_memory.sum(),2), round(consumed_memory.sum(),2), memory_percentage


# Generate vCluster based Read Write Ratio Information
def generate_read_write_ratio_infos(df_vCluster_filtered):
    sum_of_reads = df_vCluster_filtered['95th Percentile Number of Reads'].sum()
    sum_of_writes = df_vCluster_filtered['95th Percentile Number of Writes'].sum()
    overall_read_write = sum_of_reads + sum_of_writes
    if overall_read_write == 0:
        return 0, 0
    read_ratio = int(np.floor((sum_of_reads / overall_read_write)*100))
    write_ratio = int(np.ceil((sum_of_writes / overall_read_write) *100))
    return read_ratio, write_ratio


# Generate vPartition based Storage Information
def generate_Storage_infos(df_vPartition_filtered):
    storage_consumed = df_vPartition_filtered['Consumed (GiB)'].sum() / 1024
    storage_provisioned = df_vPartition_filtered['Capacity (GiB)'].sum() / 1024
    storage_percentage_temp = (storage_consumed / storage_provisioned * 100) if storage_provisioned > 0 else 0
    storage_percentage = [storage_percentage_temp, max(0, (100 - storage_percentage_temp))]
    return round(storage_provisioned,2), round(storage_consumed,2), storage_percentage


def _format_num_col(series, decimals=2, na_rep='nicht vorhanden'):
    def _fmt(val):
        if pd.isna(val):
            return na_rep
        if decimals == 0:
            return f"{val:.0f}"
        return f"{val:.{decimals}f}"
    return series.apply(_fmt)


# Generate vHost Overview Section
def generate_vHosts_overview_df(df_vHosts_filtered):
    total_ghz = ((df_vHosts_filtered['CPU Cores'] * df_vHosts_filtered['CPU Speed']) / 1000).sum().astype(np.float32)
    consumed_ghz = ((df_vHosts_filtered['CPU Cores'] * df_vHosts_filtered['CPU Speed'] * (df_vHosts_filtered['CPU Usage']/100)) / 1000).sum().astype(np.float32)
    max_core_amount = df_vHosts_filtered['CPU Cores'].max().astype(np.float32)
    max_frequency_amount = df_vHosts_filtered['CPU Speed'].max().astype(np.float32)
    average_frequency_amount = df_vHosts_filtered['CPU Speed'].mean().astype(np.float32)
    max_usage_amount = df_vHosts_filtered['CPU Usage'].fillna(0).max().astype(np.float32)
    average_usage_amount = df_vHosts_filtered['CPU Usage'].fillna(0).mean().astype(np.float32)
    pCPU_df = pd.DataFrame({
        'pCPU': ["Gesamt Ghz","Gesamt Ghz in Benutzung","Max Core pro Host", "Max Taktrate / Prozessor (Mhz)","Ø Taktrate / Prozessor (Mhz)", "Max CPU Nutzung (%)", "Ø CPU Nutzung (%)"],
        'Werte': [f"{v:.2f}" for v in [total_ghz, consumed_ghz, max_core_amount, max_frequency_amount, average_frequency_amount, max_usage_amount, average_usage_amount]]
    })

    total_memory = df_vHosts_filtered['Memory Size'].sum().astype(np.float32)
    consumed_memory = (df_vHosts_filtered['Memory Size'] * (df_vHosts_filtered['Memory Usage']/100)).sum().astype(np.float32)
    max_pRAM_amount = df_vHosts_filtered['Memory Size'].max().astype(np.float32)
    max_pRAM_usage = df_vHosts_filtered['Memory Usage'].fillna(0).max().astype(np.float32)
    average_pRAM_usage = df_vHosts_filtered['Memory Usage'].fillna(0).mean().astype(np.float32)
    memory_df = pd.DataFrame({
        'pMemory': ["Gesamt RAM (GiB)","Gesamt RAM in Benutzung (GiB)","Max RAM pro Host", "Max RAM Nutzung (%)","Ø RAM Nutzung (%)"],
        'Werte': [f"{v:.2f}" for v in [total_memory, consumed_memory, max_pRAM_amount, max_pRAM_usage, average_pRAM_usage]]
    })

    host_amount = round(df_vHosts_filtered.shape[0])
    sockets_amount = round(df_vHosts_filtered['CPUs'].sum())
    cores_amount = round(df_vHosts_filtered['CPU Cores'].sum())
    max_vm_host = round(df_vHosts_filtered['VMs'].max())
    average_vm_host = round(df_vHosts_filtered['VMs'].mean())
    hardware_df = pd.DataFrame({
        'vHost': ["Anzahl Hosts", "Anzahl pSockets","Anzahl pCores", "Max VM pro Host", "Ø VM pro Host"],
        'Werte': [str(v) for v in [host_amount, sockets_amount, cores_amount, max_vm_host, average_vm_host]]
    })

    return pCPU_df, memory_df, hardware_df


# Generate Top10 VMs based on vCPU (on)
def generate_top10_vCPU_VMs_df(df_vCPU_filtered):
    df_vCPU_filtered_vm_on = df_vCPU_filtered.query("`Power State`=='poweredOn'")
    top_vms_vCPU = df_vCPU_filtered_vm_on[['VM Name','vCPUs']].nlargest(10,'vCPUs')
    return top_vms_vCPU


# Generate Top10 VMs based on vMemory (on)
def generate_top10_vMemory_VMs_df(df_vMemory_filtered):
    df_vMemory_filtered_vm_on = df_vMemory_filtered.query("`Power State`=='poweredOn'")
    top_vms_vMemory = df_vMemory_filtered_vm_on[['VM Name','Size (GiB)']].nlargest(10,'Size (GiB)').copy()
    top_vms_vMemory['Size (GiB)'] = _format_num_col(top_vms_vMemory['Size (GiB)'], decimals=0)
    return top_vms_vMemory


# Generate Top10 VMs based on vStorage consumed
def generate_top10_vStorage_consumed_VMs_df(df_vmList_filtered):
    top_vms_vStorage_consumed = df_vmList_filtered[['VM Name','Consumed (GiB)']].nlargest(10,'Consumed (GiB)').copy()
    top_vms_vStorage_consumed["Consumed (GiB)"] = top_vms_vStorage_consumed["Consumed (GiB)"] / 1024
    top_vms_vStorage_consumed = top_vms_vStorage_consumed.rename(columns={'Consumed (GiB)': 'Consumed (TiB)'})
    top_vms_vStorage_consumed['Consumed (TiB)'] = _format_num_col(top_vms_vStorage_consumed['Consumed (TiB)'], decimals=2)
    return top_vms_vStorage_consumed


# Generate Guest OS df
def generate_guest_os_df(df_vmList_filtered):
    counts = df_vmList_filtered['Guest OS'].value_counts()
    guest_os_df = pd.DataFrame({
        'Gastbetriebssystem': counts.index.astype(str),
        'Guest OS': counts.values.astype(int)
    })
    return guest_os_df


# Generate vRAM Overview Section
def generate_vRAM_overview_df(df_vMemory_filtered):
    df_vMemory_filtered_on = df_vMemory_filtered.query("`Power State`=='poweredOn'")
    df_vMemory_filtered_off = df_vMemory_filtered.query("`Power State`=='poweredOff'")

    vRAM_provisioned_on = df_vMemory_filtered_on['Size (GiB)'].sum()
    vRAM_provisioned_off = df_vMemory_filtered_off['Size (GiB)'].sum()
    vRAM_provisioned_total = df_vMemory_filtered['Size (GiB)'].sum()
    vRAM_provisioned_max_on = df_vMemory_filtered_on['Size (GiB)'].max()
    vRAM_provisioned_average_on = df_vMemory_filtered_on['Size (GiB)'].mean()
    vRAM_provisioned_df = pd.DataFrame({
        'Kategorie': ["vRAM - On","vRAM - Off","vRAM - Gesamt", "Max vRAM pro VM (On)","Ø vRAM pro VM (On)"],
        'GiB': _format_num_col(pd.Series([vRAM_provisioned_on, vRAM_provisioned_off, vRAM_provisioned_total, vRAM_provisioned_max_on, vRAM_provisioned_average_on]), decimals=2)
    })

    vMemory_provisioned = df_vMemory_filtered_on["Size (GiB)"].sum()
    vMemory_peak = df_vMemory_filtered_on["Peak #"].sum()
    vMemory_average = df_vMemory_filtered_on["Average #"].sum()
    vMemory_median = df_vMemory_filtered_on["Median #"].sum()
    vMemory_95_percentile = df_vMemory_filtered_on["95th Percentile #"].sum()
    vMemory_overview_df = pd.DataFrame({
        'Kennzahl': ["Provisioned", "Peak", "Average", "Median", "95th Percentile"],
        'GiB': _format_num_col(pd.Series([vMemory_provisioned, vMemory_peak, vMemory_average, vMemory_median, vMemory_95_percentile]), decimals=2)
    })

    return vRAM_provisioned_df, vMemory_overview_df


# Generate vCPU overview
def generate_vCPU_overview_df(df_vCPU_filtered,df_vHosts_filtered):
    df_vCPU_filtered_on = df_vCPU_filtered.query("`Power State`=='poweredOn'")
    df_vCPU_filtered_off = df_vCPU_filtered.query("`Power State`=='poweredOff'")

    vCPU_provisioned_on = df_vCPU_filtered_on['vCPUs'].sum()
    vCPU_provisioned_off = df_vCPU_filtered_off['vCPUs'].sum()
    vCPU_provisioned_total = df_vCPU_filtered['vCPUs'].sum()
    vCPU_provisioned_max_on = df_vCPU_filtered_on['vCPUs'].max()
    vCPU_provisioned_average_on = df_vCPU_filtered_on['vCPUs'].mean()
    total_cores = df_vHosts_filtered['CPU Cores'].sum()
    vCPU_provisioned_core_on = df_vCPU_filtered_on['vCPUs'].sum() / total_cores if total_cores > 0 else 0

    if df_vHosts_filtered.shape[0] > 1:
        vCPU_provisioned_core_on_n_1 = df_vCPU_filtered_on['vCPUs'].sum() / ((total_cores / df_vHosts_filtered.shape[0]) * (df_vHosts_filtered.shape[0]-1))
        vCPU_provisioned_core_total_n_1 = df_vCPU_filtered['vCPUs'].sum() / ((total_cores / df_vHosts_filtered.shape[0]) * (df_vHosts_filtered.shape[0]-1))
    else:
        vCPU_provisioned_core_on_n_1 = 0
        vCPU_provisioned_core_total_n_1 = 0

    vCPU_provisioned_core_total = df_vCPU_filtered['vCPUs'].sum() / total_cores if total_cores > 0 else 0
    vCPU_provisioned_df = pd.DataFrame({
        'Kategorie': ["vCPU - On","vCPU - Off","vCPU - Gesamt", "Max vCPU pro VM (On)","Ø vCPU pro VM (On)", "vCPU pro Core (On)", "vCPU pro Core bei N-1 (On)", "vCPU pro Core (Gesamt)", "vCPU pro Core bei N-1 (Gesamt)"],
        'vCPUs': _format_num_col(pd.Series([vCPU_provisioned_on, vCPU_provisioned_off, vCPU_provisioned_total, vCPU_provisioned_max_on, vCPU_provisioned_average_on, vCPU_provisioned_core_on, vCPU_provisioned_core_on_n_1, vCPU_provisioned_core_total, vCPU_provisioned_core_total_n_1]), decimals=2)
    })

    vCPU_provisioned = df_vCPU_filtered_on["vCPUs"].sum()
    vCPU_peak = df_vCPU_filtered_on["Peak #"].sum()
    vCPU_average = df_vCPU_filtered_on["Average #"].sum()
    vCPU_median = df_vCPU_filtered_on["Median #"].sum()
    vCPU_95_percentile = df_vCPU_filtered_on["95th Percentile #"].sum()
    vCPU_overview_df = pd.DataFrame({
        'Kennzahl': ["Provisioned", "Peak", "Average", "Median", "95th Percentile"],
        'vCPUs': _format_num_col(pd.Series([vCPU_provisioned, vCPU_peak, vCPU_average, vCPU_median, vCPU_95_percentile]), decimals=0)
    })

    return vCPU_provisioned_df, vCPU_overview_df


# Generate Bar charts for vCPU & vMemory
def generate_bar_charts(df_vCPU_or_vMemory, y_axis_name, chart_height):
    bar_chart_names = ['Provisioned', 'Peak', 'Average', 'Median', '95th Percentile']
    chart_df = df_vCPU_or_vMemory.copy()
    chart_df[y_axis_name] = pd.to_numeric(chart_df[y_axis_name], errors="coerce")

    bar_chart = px.bar(
                chart_df,
                x = "Kennzahl",
                y = y_axis_name,
                text=bar_chart_names
            )
    bar_chart.update_traces(marker_color=['#F36D21', '#4C4C4E', '#6560AB', '#3ABFEF', '#034EA2'])
    bar_chart.update_layout(
            margin=dict(l=10, r=10, t=20, b=10,pad=4), autosize=True, height = chart_height,
            xaxis={'visible': False, 'showticklabels': False}
        )
    bar_chart.update_traces(texttemplate='%{text}', textposition='outside',textfont_size=14, cliponaxis= False)

    bar_chart.add_layout_image(background_image)

    bar_chart_config = { 'staticPlot': True}

    return bar_chart, bar_chart_config


def round_up_2_decimals(n):
    multiplier = 10 ** 2
    return np.ceil(n * multiplier) / multiplier


def round_up(n, decimals):
    multiplier = 10 ** decimals
    return np.ceil(n * multiplier) / multiplier


def generate_vStorage_overview_df(df_vPartition_filtered, df_vDisk_filtered, df_vmList_filtered, df_vSnapshot_filtered):
    df_vPartition_filtered_on = df_vPartition_filtered.query("`Power State`=='poweredOn'")
    df_vPartition_filtered_off = df_vPartition_filtered.query("`Power State`=='poweredOff'")

    vPartition_amount_vms = str(df_vPartition_filtered['MOID'].nunique())
    vPartition_amount_on = str(df_vPartition_filtered_on.shape[0])
    vPartition_amount_off = str(df_vPartition_filtered_off.shape[0])
    vPartition_amount_total = str(df_vPartition_filtered.shape[0])
    vPartition_capacity_on = f"{round_up_2_decimals(df_vPartition_filtered_on['Capacity (GiB)'].sum() / 1024):.2f} TiB"
    vPartition_capacity_off = f"{round_up_2_decimals(df_vPartition_filtered_off['Capacity (GiB)'].sum() / 1024):.2f} TiB"
    vPartition_capacity_total = f"{round_up_2_decimals(df_vPartition_filtered['Capacity (GiB)'].sum() / 1024):.2f} TiB"
    vPartition_capacity_consumed_on = f"{round_up_2_decimals(df_vPartition_filtered_on['Consumed (GiB)'].sum() / 1024):.2f} TiB"
    vPartition_capacity_consumed_off = f"{round_up_2_decimals(df_vPartition_filtered_off['Consumed (GiB)'].sum() / 1024):.2f} TiB"
    vPartition_capacity_consumed_total = f"{round_up_2_decimals(df_vPartition_filtered['Consumed (GiB)'].sum() / 1024):.2f} TiB"
    vPartition_df = pd.DataFrame({
        'vPartition': [
            "Anzahl VMs mit vPartitions", "Anzahl vPartition - On", "Anzahl vPartition - Off", "Anzahl vPartition - Gesamt",
            "Capacity consumed (On)", "Capacity consumed (Off)", "Capacity consumed (Total)",
            "Capacity provisioned (On)", "Capacity provisioned (Off)", "Capacity provisioned (Total)"
        ],
        'Werte': [
            vPartition_amount_vms, vPartition_amount_on, vPartition_amount_off, vPartition_amount_total,
            vPartition_capacity_consumed_on, vPartition_capacity_consumed_off, vPartition_capacity_consumed_total,
            vPartition_capacity_on, vPartition_capacity_off, vPartition_capacity_total
        ]
    })

    df_vDisk_filtered_on = df_vDisk_filtered.query("`Power State`=='poweredOn'")
    df_vDisk_filtered_off = df_vDisk_filtered.query("`Power State`=='poweredOff'")
    df_vDisk_filtered_on_thin = df_vDisk_filtered_on.query("`Thin Provisioned`==True")
    df_vDisk_filtered_off_thin = df_vDisk_filtered_off.query("`Thin Provisioned`==True")
    df_vDisk_filtered_total_thin = df_vDisk_filtered.query("`Thin Provisioned`==True")
    vDisk_amount_vms = str(df_vDisk_filtered['MOID'].nunique())
    vDisk_amount_on = str(df_vDisk_filtered_on.shape[0])+" ("+str(df_vDisk_filtered_on_thin.shape[0])+" Thin)"
    vDisk_amount_off = str(df_vDisk_filtered_off.shape[0])+" ("+str(df_vDisk_filtered_off_thin.shape[0])+" Thin)"
    vDisk_amount_total = str(df_vDisk_filtered.shape[0])+" ("+str(df_vDisk_filtered_total_thin.shape[0])+" Thin)"
    vDisk_capacity_on = f"{round_up_2_decimals(df_vDisk_filtered_on['Capacity (GiB)'].sum() / 1024):.2f} TiB"
    vDisk_capacity_off = f"{round_up_2_decimals(df_vDisk_filtered_off['Capacity (GiB)'].sum() / 1024):.2f} TiB"
    vDisk_capacity_total = f"{round_up_2_decimals(df_vDisk_filtered['Capacity (GiB)'].sum() / 1024):.2f} TiB"
    vDisk_df = pd.DataFrame({
        'vDisk': [
            "Anzahl VMs mit vDisks", "Anzahl vDisk - On", "Anzahl vDisk - Off", "Anzahl vDisk - Gesamt",
            "Capacity (On)", "Capacity (Off)", "Capacity (Gesamt)"
        ],
        'Werte': [
            vDisk_amount_vms, vDisk_amount_on, vDisk_amount_off, vDisk_amount_total,
            vDisk_capacity_on, vDisk_capacity_off, vDisk_capacity_total
        ]
    })

    vDisk_for_VMs_not_in_vPartition = pd.merge(df_vDisk_filtered[['VM Name','Capacity (GiB)','Power State','MOID']],df_vPartition_filtered[['MOID']].drop_duplicates(),on='MOID', how='left', indicator=True).query("`_merge`=='left_only'").drop("_merge", axis=1)
    vDisk_for_VMs_not_in_vPartition_filtered_on = vDisk_for_VMs_not_in_vPartition.query("`Power State`=='poweredOn'")
    vDisk_for_VMs_not_in_vPartition_filtered_on_value = round_up_2_decimals(vDisk_for_VMs_not_in_vPartition_filtered_on['Capacity (GiB)'].sum() / 1024)
    vDisk_for_VMs_not_in_vPartition_filtered_off = vDisk_for_VMs_not_in_vPartition.query("`Power State`=='poweredOff'")
    vDisk_for_VMs_not_in_vPartition_filtered_off_value = round_up_2_decimals(vDisk_for_VMs_not_in_vPartition_filtered_off['Capacity (GiB)'].sum() / 1024)
    vDisk_for_VMs_not_in_vPartition_filtered_total_value = round_up_2_decimals(vDisk_for_VMs_not_in_vPartition['Capacity (GiB)'].sum() / 1024)

    df_vmList_filtered_on = df_vmList_filtered.query("`Power State`=='poweredOn'")
    df_vmList_filtered_off = df_vmList_filtered.query("`Power State`=='poweredOff'")
    df_vmList_filtered_on_thin = df_vmList_filtered_on.query("`Thin Provisioned`==True")
    df_vmList_filtered_off_thin = df_vmList_filtered_off.query("`Thin Provisioned`==True")
    df_vmList_filtered_total_thin = df_vmList_filtered.query("`Thin Provisioned`==True")

    vmList_amount_on = str(df_vmList_filtered_on.shape[0])+" ("+str(df_vmList_filtered_on_thin.shape[0])+" Thin)"
    vmList_amount_off = str(df_vmList_filtered_off.shape[0])+" ("+str(df_vmList_filtered_off_thin.shape[0])+" Thin)"
    vmList_amount_total = str(df_vmList_filtered.shape[0])+" ("+str(df_vmList_filtered_total_thin.shape[0])+" Thin)"

    vmList_capacity_on = f"{round_up_2_decimals((df_vmList_filtered_on['Capacity (GiB)'].sum() / 1024) + vDisk_for_VMs_not_in_vPartition_filtered_on_value):.2f} TiB"
    vmList_capacity_off = f"{round_up_2_decimals((df_vmList_filtered_off['Capacity (GiB)'].sum() / 1024) + vDisk_for_VMs_not_in_vPartition_filtered_off_value):.2f} TiB"
    vmList_capacity_total = f"{round_up_2_decimals((df_vmList_filtered['Capacity (GiB)'].sum() / 1024) + vDisk_for_VMs_not_in_vPartition_filtered_total_value):.2f} TiB"

    vDisk_for_VMs_not_in_vPartition_filtered_on_value_80 = vDisk_for_VMs_not_in_vPartition_filtered_on_value * 0.8
    vDisk_for_VMs_not_in_vPartition_filtered_off_value_80 = vDisk_for_VMs_not_in_vPartition_filtered_off_value * 0.8
    vDisk_for_VMs_not_in_vPartition_filtered_total_value_80 = vDisk_for_VMs_not_in_vPartition_filtered_total_value * 0.8
    vmList_consumed_on = f"{round_up_2_decimals((df_vmList_filtered_on['Consumed (GiB)'].sum() / 1024)+(vDisk_for_VMs_not_in_vPartition_filtered_on_value_80)):.2f} TiB"
    vmList_consumed_off = f"{round_up_2_decimals((df_vmList_filtered_off['Consumed (GiB)'].sum() / 1024)+(vDisk_for_VMs_not_in_vPartition_filtered_off_value_80)):.2f} TiB"
    vmList_consumed_total = f"{round_up_2_decimals((df_vmList_filtered['Consumed (GiB)'].sum() / 1024)+(vDisk_for_VMs_not_in_vPartition_filtered_total_value_80)):.2f} TiB"

    vmList_df = pd.DataFrame({
        'VMs': [
            "Anzahl VMs - On", "Anzahl VMs - Off", "Anzahl VMs - Gesamt",
            "VM Consumed (On)", "VM Consumed (Off)", "VM Consumed (Gesamt)",
            "VM Capacity (On)", "VM Capacity (Off)", "VM Capacity (Gesamt)"
        ],
        'Werte': [
            vmList_amount_on, vmList_amount_off, vmList_amount_total,
            vmList_consumed_on, vmList_consumed_off, vmList_consumed_total,
            vmList_capacity_on, vmList_capacity_off, vmList_capacity_total
        ]
    })

    vSnapshot_from_vms = str(df_vSnapshot_filtered['MOID'].nunique())
    vSnapshot_amount = str(df_vSnapshot_filtered.shape[0])
    vSnapshot_size = f"{round_up_2_decimals(df_vSnapshot_filtered['Size (GiB)'].sum() / 1024):.2f} TiB"
    vSnapshot_df = pd.DataFrame({
        'vSnapshot': ["Anzahl VMs mit vSnapshots", "Anzahl vSnapshots", "vSnapshot Kapazität"],
        'Werte': [vSnapshot_from_vms, vSnapshot_amount, vSnapshot_size]
    })

    return vPartition_df, vDisk_df, vmList_df, vSnapshot_df


# Generate vStorage Chart Diagram
def generate_storage_charts(vmList_df):
    vm_capacity_provisioned_overall = float(vmList_df.iloc[8]['Werte'].replace(' TiB', ''))
    vm_capacity_consumed_overall = float(vmList_df.iloc[5]['Werte'].replace(' TiB', ''))

    storage_df = pd.DataFrame({
        'Type': ["Provisioned", "Consumed"],
        'Werte': [vm_capacity_provisioned_overall, vm_capacity_consumed_overall]
    })

    storage_chart = px.funnel(storage_df, x='Type', y='Werte')
    storage_chart.update_layout(
            margin=dict(l=10, r=10, t=10, b=10,pad=4), autosize=True, height=295,
            xaxis={'visible': False, 'showticklabels': True}, yaxis={'visible': False, 'showticklabels': False}
            )

    storage_chart.update_traces(marker_color=['#F36D21', '#034EA2'],texttemplate = "<b>%{label}:</b><br> %{value} TiB", textposition='inside',textfont_size=18, textfont_color=['#000000','#FFFFFF'], cliponaxis= False)
    storage_chart_config = { 'staticPlot': True}
    storage_chart.add_layout_image(background_image)

    return storage_chart, storage_chart_config


# Calculate vCPU Sizing Results
def calculate_sizing_result_vCPU(vCPU_provisioned_df, vCPU_overview_df):
    if st.session_state['vCPU_selectbox'] == 'On VMs - 95th Percentile vCPUs *':
        vCPU_value = float(vCPU_overview_df.iloc[4, 1])
    elif st.session_state['vCPU_selectbox'] == 'On VMs - Peak vCPUs':
        vCPU_value = float(vCPU_overview_df.iloc[1, 1])
    elif st.session_state['vCPU_selectbox'] == 'On VMs - Provisioned vCPUs':
        vCPU_value = float(vCPU_overview_df.iloc[0, 1])
    elif st.session_state['vCPU_selectbox'] == 'On und Off VMs - Provisioned vCPUs':
        vCPU_value = float(vCPU_provisioned_df.iloc[2, 1])
    elif st.session_state['vCPU_selectbox'] == 'On VMs - Average vCPUs':
        vCPU_value = float(vCPU_overview_df.iloc[2, 1])
    elif st.session_state['vCPU_selectbox'] == 'On VMs - Median vCPUs':
        vCPU_value = float(vCPU_overview_df.iloc[3, 1])

    vCPU_value = int(np.ceil(vCPU_value))
    vCPU_value_calc = int(np.ceil(vCPU_value*(1+(int(st.session_state['vCPU_slider'])/100))))

    st.session_state['vCPU_basis'] = str(vCPU_value)
    st.session_state['vCPU_final'] = str(vCPU_value_calc)
    st.session_state['vCPU_growth'] = str(vCPU_value_calc-vCPU_value)


# Calculate vRAM Sizing Results
def calculate_sizing_result_vRAM(vRAM_provisioned_df, vMemory_overview_df):
    if st.session_state['vRAM_selectbox'] == 'On VMs - Provisioned vMemory *':
        vRAM_value = float(vRAM_provisioned_df.iloc[0, 1])
    elif st.session_state['vRAM_selectbox'] == 'On und Off VMs - Provisioned vMemory':
        vRAM_value = float(vRAM_provisioned_df.iloc[2, 1])
    elif st.session_state['vRAM_selectbox'] == 'On VMs - Peak vMemory':
        vRAM_value = float(vMemory_overview_df.iloc[1, 1])
    elif st.session_state['vRAM_selectbox'] == 'On VMs - 95th Percentile vMemory':
        vRAM_value = float(vMemory_overview_df.iloc[4, 1])
    elif st.session_state['vRAM_selectbox'] == 'On VMs - Average vMemory':
        vRAM_value = float(vMemory_overview_df.iloc[2, 1])
    elif st.session_state['vRAM_selectbox'] == 'On VMs - Median vMemory':
        vRAM_value = float(vMemory_overview_df.iloc[3, 1])

    vRAM_value = round_up_2_decimals(vRAM_value)
    vRAM_value_calc = int(np.ceil(vRAM_value*(1+(int(st.session_state['vRAM_slider'])/100))))
    vRAM_value_diff = round((vRAM_value_calc-vRAM_value),2)

    st.session_state['vRAM_basis'] = str(vRAM_value)
    st.session_state['vRAM_final'] = str(vRAM_value_calc)
    st.session_state['vRAM_growth'] = str(vRAM_value_diff)


# Calculate vStorage Sizing Results
def calculate_sizing_result_vStorage(vmList_df):
    if st.session_state['vStorage_selectbox'] == 'On und Off VMs - Consumed VM Storage *':
        vStorage_value = float(vmList_df.iloc[5]['Werte'].replace(' TiB', ''))
    elif st.session_state['vStorage_selectbox'] == 'On VMs - Consumed VM Storage':
        vStorage_value = float(vmList_df.iloc[3]['Werte'].replace(' TiB', ''))
    elif st.session_state['vStorage_selectbox'] == 'On und Off VMs - Provisioned VM Storage':
        vStorage_value = float(vmList_df.iloc[8]['Werte'].replace(' TiB', ''))
    elif st.session_state['vStorage_selectbox'] == 'On VMs - Provisioned VM Storage':
        vStorage_value = float(vmList_df.iloc[6]['Werte'].replace(' TiB', ''))

    vStorage_value = round_up_2_decimals(vStorage_value)
    vStorage_value_calc = int(np.ceil(vStorage_value*(1+(int(st.session_state['vStorage_slider'])/100))))
    vStorage_value_diff = round((vStorage_value_calc-vStorage_value),2)

    st.session_state['vStorage_basis'] = str(vStorage_value)
    st.session_state['vStorage_final'] = str(vStorage_value_calc)
    st.session_state['vStorage_growth'] = str(vStorage_value_diff)