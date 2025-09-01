import os
import subprocess
import schedule
import time
import logging
from datetime import datetime
import platform

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('pipeline_scheduler.log'),
        logging.StreamHandler()  # Also log to console
    ]
)
logger = logging.getLogger(__name__)

def find_data_ingestion_dirs(base_dir):
    """
    Recursively search for subdirectories containing at least one Python script.
    Returns a list of directory paths found.
    """
    found_dirs = []
    for root, dirs, files in os.walk(base_dir):
        if any(f.endswith('.py') for f in files):
            found_dirs.append(root)
    return found_dirs

def find_scripts_in_dir(directory):
    """Return a list of all Python script file paths in the given directory and its subfolders."""
    scripts = []
    for root, dirs, files in os.walk(directory):
        for f in files:
            if f.endswith('.py'):
                scripts.append(os.path.join(root, f))
    return scripts

def get_terminal_command(script_path):
    """Get the appropriate terminal command based on the operating system."""
    system = platform.system().lower()
    script_name = os.path.basename(script_path)
    script_dir = os.path.dirname(script_path)
    
    if system == "windows":
        # Windows - use cmd with /k to keep window open
        title = f"Pipeline: {script_name}"
        cmd = [
            "cmd", "/c", "start", 
            f'"{title}"',  # Window title
            "cmd", "/k",   # Keep window open after execution
            "cd", "/d", f'"{script_dir}"', "&&",  # Change directory
            "python", f'"{script_path}"', "&&",   # Run the script
            "echo.", "&&",  # Empty line
            "echo Script completed. Press any key to close this window...", "&&",
            "pause"  # Wait for user input before closing
        ]
        return cmd
    
    elif system == "darwin":  # macOS
        # macOS - use Terminal.app
        apple_script = f'''
        tell application "Terminal"
            activate
            do script "cd '{script_dir}' && python '{script_path}' && echo '' && echo 'Script completed. Press any key to close...' && read -n 1"
        end tell
        '''
        return ["osascript", "-e", apple_script]
    
    else:  # Linux and other Unix-like systems
        # Try different terminal emulators
        terminals = ["gnome-terminal", "konsole", "xterm", "x-terminal-emulator"]
        
        for terminal in terminals:
            if subprocess.run(["which", terminal], capture_output=True).returncode == 0:
                if terminal == "gnome-terminal":
                    return [
                        terminal, "--title", f"Pipeline: {script_name}",
                        "--", "bash", "-c",
                        f"cd '{script_dir}' && python '{script_path}'; echo; echo 'Script completed. Press any key to close...'; read -n 1"
                    ]
                elif terminal == "konsole":
                    return [
                        terminal, "--title", f"Pipeline: {script_name}",
                        "-e", "bash", "-c",
                        f"cd '{script_dir}' && python '{script_path}'; echo; echo 'Script completed. Press any key to close...'; read -n 1"
                    ]
                elif terminal in ["xterm", "x-terminal-emulator"]:
                    return [
                        terminal, "-title", f"Pipeline: {script_name}",
                        "-e", "bash", "-c",
                        f"cd '{script_dir}' && python '{script_path}'; echo; echo 'Script completed. Press any key to close...'; read -n 1"
                    ]
        
        # Fallback - just run in background without terminal
        logger.warning("No suitable terminal emulator found. Running without separate terminal.")
        return ["python", script_path]

def run_script_in_terminal(script_path, wait_between_scripts=2):
    """Run a single Python script in its own terminal window."""
    script_name = os.path.basename(script_path)
    logger.info(f"Launching {script_name} in new terminal window...")

    try:
        start_time = time.time()
        
        # Get the appropriate terminal command for this OS
        cmd = get_terminal_command(script_path)
        
        # Run the command (don't wait for it to complete since it's in a separate terminal)
        process = subprocess.Popen(cmd, cwd=os.path.dirname(script_path))
        
        # Log the launch
        logger.info(f"✓ Successfully launched: {script_name} (PID: {process.pid})")
        
        # Wait a bit before launching the next script to avoid overwhelming the system
        if wait_between_scripts > 0:
            logger.info(f"Waiting {wait_between_scripts} seconds before launching next script...")
            time.sleep(wait_between_scripts)
        
        return True
        
    except Exception as e:
        logger.error(f"✗ Failed to launch {script_name}: {str(e)}")
        return False

def run_script_sequential(script_path):
    """Run a single Python script sequentially (fallback method)."""
    script_name = os.path.basename(script_path)
    logger.info(f"Running {script_name} sequentially...")

    try:
        start_time = time.time()
        
        # Run the script and capture output
        result = subprocess.run(
            ['python', script_path], 
            check=True,
            cwd=os.path.dirname(script_path),
            timeout=300  # 5 minute timeout per script
        )
        
        end_time = time.time()
        execution_time = end_time - start_time
        
        logger.info(f"✓ Successfully completed: {script_name} (Duration: {execution_time:.2f}s)")
        return True
        
    except subprocess.TimeoutExpired:
        logger.error(f"✗ Script {script_name} timed out after 5 minutes")
        return False
        
    except subprocess.CalledProcessError as e:
        logger.error(f"✗ Script {script_name} failed with return code {e.returncode}")
        return False
        
    except Exception as e:
        logger.error(f"✗ Unexpected error running {script_name}: {str(e)}")
        return False

def run_data_ingestion_pipeline(use_separate_terminals=True, wait_between_scripts=2):
    """Run all Python scripts in all data ingestion directories."""
    logger.info("=" * 60)
    logger.info(f"Starting data ingestion pipeline run at {datetime.now()}")
    if use_separate_terminals:
        logger.info("Mode: Separate terminal windows for each script")
    else:
        logger.info("Mode: Sequential execution in current terminal")
    logger.info("=" * 60)
    
    # Find the base data ingestion directory
    base_data_dir = os.path.join(os.path.dirname(__file__), 'data_ingestion')
    
    if not os.path.exists(base_data_dir):
        logger.error(f"Base data ingestion directory not found: {base_data_dir}")
        return
    
    # Find all directories containing Python scripts
    script_dirs = find_data_ingestion_dirs(base_data_dir)
    
    if not script_dirs:
        logger.warning(f"No directories with Python scripts found in {base_data_dir}")
        return
    
    logger.info(f"Found {len(script_dirs)} directories containing Python scripts")
    
    # Collect all scripts from all directories
    all_scripts = []
    for directory in script_dirs:
        scripts = find_scripts_in_dir(directory)
        all_scripts.extend(scripts)
    
    # Sort scripts for consistent execution order
    all_scripts.sort()
    
    if not all_scripts:
        logger.warning("No Python scripts found in any directory")
        return
    
    logger.info(f"Found {len(all_scripts)} Python scripts to execute")
    
    successful_launches = 0
    failed_launches = 0
    
    # Run each script
    for script_path in all_scripts:
        if use_separate_terminals:
            if run_script_in_terminal(script_path, wait_between_scripts):
                successful_launches += 1
            else:
                failed_launches += 1
        else:
            if run_script_sequential(script_path):
                successful_launches += 1
            else:
                failed_launches += 1
            time.sleep(1)  # Small delay between sequential runs
    
    # Summary
    logger.info("-" * 60)
    logger.info(f"Pipeline launch completed at {datetime.now()}")
    if use_separate_terminals:
        logger.info(f"Summary: {successful_launches} scripts launched successfully, {failed_launches} failed to launch")
        logger.info("Note: Scripts are running in separate terminals. Check individual terminal windows for execution status.")
    else:
        logger.info(f"Summary: {successful_launches} successful, {failed_launches} failed")
    logger.info("=" * 60)

def main():
    """Main function to run the data ingestion pipeline."""
    try:
        # Set use_separate_terminals=True to launch each script in its own terminal
        # Set use_separate_terminals=False to run scripts sequentially in current terminal
        # Set wait_between_scripts to control delay between launching scripts (seconds)
        run_data_ingestion_pipeline(
            use_separate_terminals=True,
            wait_between_scripts=2
        )
    except Exception as e:
        logger.error(f"Pipeline execution failed: {str(e)}")

if __name__ == "__main__":
    logger.info("Pipeline scheduler starting up...")
    logger.info(f"Operating System: {platform.system()}")
    
    # Show discovered directories for debugging
    base_data_dir = os.path.join(os.path.dirname(__file__), 'data_ingestion')
    script_dirs = find_data_ingestion_dirs(base_data_dir) if os.path.exists(base_data_dir) else []
    logger.info(f"Found {len(script_dirs)} directories with Python scripts:")
    for directory in script_dirs:
        script_count = len(find_scripts_in_dir(directory))
        logger.info(f"  {directory} ({script_count} scripts)")
    
    # Run once immediately on startup
    logger.info("Running initial pipeline execution...")
    main()
    
    # Ask user if they want to continue with scheduling
    try:
        user_input = input("\nDo you want to schedule this pipeline to run every 3 days? (y/n): ").lower().strip()
        if user_input in ['y', 'yes']:
            # Schedule to run every 3 days
            schedule.every(3).days.do(main)
            logger.info("Pipeline scheduled to run every 3 days")
            logger.info("Press Ctrl+C to stop the scheduler")
            
            while True:
                try:
                    schedule.run_pending()
                    time.sleep(60)  # Check every minute
                except KeyboardInterrupt:
                    logger.info("Pipeline scheduler stopped by user")
                    break
                except Exception as e:
                    logger.error(f"Scheduler error: {str(e)}")
                    time.sleep(60)  # Continue running even if there's an error
        else:
            logger.info("Pipeline execution completed. Scheduling skipped.")
            
    except KeyboardInterrupt:
        logger.info("Pipeline scheduler stopped by user")
    except Exception as e:
        logger.error(f"Error getting user input: {str(e)}")
        logger.info("Proceeding without scheduling.")
        