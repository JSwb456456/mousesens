import os
import sys
import time
import difflib
from dotenv import load_dotenv
from seleniumbase import Driver

# ANSI Colors for beautiful output
class Colors:
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'

def print_header(title):
    print(f"\n{Colors.BOLD}{Colors.CYAN}{'=' * 50}")
    print(f" {title.center(48)}")
    print(f"{'=' * 50}{Colors.ENDC}")

def clean_and_translate(text):
    translations = {
        "sensibilidade 1:": "Sensitivity 1:",
        "sensibilidade 2:": "Sensitivity 2:",
        "distância de 360°:": "360° Distance:",
        "distncia de 360:": "360° Distance:",
        "fov configurado:": "Configured FOV:",
        "discrepância máxima:": "Max Discrepancy:",
        "discrepncia mxima:": "Max Discrepancy:",
        "centímetros": "cm",
        "centmetros": "cm",
        "polegadas": "inches",
        "nenhum jogo selecionado": "No game selected",
        "por favor selecione um jogo": "Please select a game",
        "selecione um jogo para converter de": "Select a game to convert from",
        "selecione um jogo para converter para": "Select a game to convert to"
    }
    
    lines = text.split('\n')
    cleaned_lines = []
    for line in lines:
        line_strip = line.strip()
        if not line_strip:
            continue
        
        lower_line = line_strip.lower()
        for pattern, replacement in translations.items():
            if pattern in lower_line:
                start_idx = lower_line.find(pattern)
                end_idx = start_idx + len(pattern)
                line_strip = line_strip[:start_idx] + replacement + line_strip[end_idx:]
                lower_line = line_strip.lower()
                
        cleaned_lines.append(line_strip)
        
    return cleaned_lines

def format_sensitivity(sens_str, is_portuguese):
    try:
        val_float = float(sens_str)
        if val_float.is_integer():
            return str(int(val_float))
        if is_portuguese:
            return str(val_float).replace('.', ',')
        return str(val_float)
    except ValueError:
        return sens_str

def pair_labels_and_values(lines):
    paired = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.endswith(':'):
            paired.append(line)
            i += 1
        else:
            if i + 1 < len(lines):
                paired.append(f"{line} {lines[i+1]}")
                i += 2
            else:
                paired.append(line)
                i += 1
    return paired

def find_matching_games(search_term, game_list):
    search_term_lower = search_term.lower()
    matches = []
    
    # 1. Substring matching
    for game_name, game_id in game_list:
        if search_term_lower in game_name.lower():
            matches.append((game_name, game_id))
            
    # 2. Fuzzy matching (if no substring matches found)
    if not matches:
        names = [g[0] for g in game_list]
        close_names = difflib.get_close_matches(search_term, names, n=10, cutoff=0.4)
        for name in close_names:
            for game_name, game_id in game_list:
                if game_name == name and (game_name, game_id) not in matches:
                    matches.append((game_name, game_id))
                    
    return matches

def select_game_interactively(search_term, game_list):
    matches = find_matching_games(search_term, game_list)
    
    if not matches:
        print(f"{Colors.FAIL}No games found matching '{search_term}'. Please try again.{Colors.ENDC}")
        return None
        
    if len(matches) == 1:
        return matches[0]
        
    # Multiple matches
    print(f"\n{Colors.WARNING}Multiple games found matching '{search_term}':{Colors.ENDC}")
    for idx, (name, _) in enumerate(matches, 1):
        print(f"  {idx}. {name}")
        
    while True:
        try:
            choice = input(f"\nChoose a game (1-{len(matches)}) or press Enter to cancel: ").strip()
            if not choice:
                return None
            choice_idx = int(choice) - 1
            if 0 <= choice_idx < len(matches):
                return matches[choice_idx]
            else:
                print(f"{Colors.FAIL}Invalid choice. Please enter a number between 1 and {len(matches)}.{Colors.ENDC}")
        except ValueError:
            print(f"{Colors.FAIL}Please enter a valid number.{Colors.ENDC}")

def main():
    # Load environment variables
    dotenv_path = os.path.join(os.path.dirname(__file__), '.env')
    load_dotenv(dotenv_path)
    
    origin_game_name = os.getenv("ORIGIN_GAME", "Apex Legends")
    origin_dpi = os.getenv("ORIGIN_DPI", "1000")
    origin_sens = os.getenv("ORIGIN_SENS", "3")
    
    print_header("Mouse Sensitivity Converter")
    print(f"{Colors.GREEN}Default Settings (from .env):{Colors.ENDC}")
    print(f"  Source Game: {origin_game_name}")
    print(f"  Source DPI:  {origin_dpi}")
    print(f"  Source Sens: {origin_sens}\n")
    
    print(f"{Colors.BLUE}Initializing headless browser (Undetected-Chromedriver)...{Colors.ENDC}")
    try:
        driver = Driver(uc=True, headless2=True)
    except Exception as e:
        print(f"{Colors.FAIL}Error launching browser driver: {e}{Colors.ENDC}")
        sys.exit(1)
        
    try:
        print(f"{Colors.BLUE}Loading mouse-sensitivity.com...{Colors.ENDC}")
        driver.get("https://www.mouse-sensitivity.com/")
        driver.sleep(5) # Wait for page load and Cloudflare challenge to clear
        
        # Build the list of games from the select element options
        print(f"{Colors.BLUE}Parsing game options database...{Colors.ENDC}")
        options = driver.execute_script('''
            var opts = [];
            var select = document.querySelector("#g0");
            if (select) {
                for (var i = 0; i < select.options.length; i++) {
                    var opt = select.options[i];
                    if (opt.value && opt.text.trim()) {
                        opts.push([opt.text.trim(), opt.value]);
                    }
                }
            }
            return opts;
        ''')
        
        if not options:
            print(f"{Colors.FAIL}Failed to load game options from page. The page structure might have changed.{Colors.ENDC}")
            return
            
        print(f"{Colors.GREEN}Successfully cached {len(options)} games from database.{Colors.ENDC}")
        
        # Resolve source game ID
        source_game = None
        source_matches = find_matching_games(origin_game_name, options)
        if source_matches:
            # Exact match or first match
            for m in source_matches:
                if m[0].lower() == origin_game_name.lower():
                    source_game = m
                    break
            if not source_game:
                source_game = source_matches[0]
            print(f"Resolved Source Game: {Colors.BOLD}{source_game[0]}{Colors.ENDC} (ID: {source_game[1]})\n")
        else:
            print(f"{Colors.FAIL}Could not find origin game '{origin_game_name}' in database.{Colors.ENDC}")
            sys.exit(1)
            
        # Check if page is in Portuguese to format decimals correctly
        is_portuguese = False
        try:
            body_text = driver.find_element(by="css selector", value="body").text
            if "sensibilidade" in body_text.lower():
                is_portuguese = True
        except Exception:
            pass
            
        formatted_sens = format_sensitivity(origin_sens, is_portuguese)
        
        # Select source game and enter DPI/Sens once at startup
        driver.execute_script(f'''
            var select = $("#g0");
            select.val("{source_game[1]}").trigger("change");
            var event = $.Event("select2:select", {{
                params: {{ data: {{ id: "{source_game[1]}" }} }}
            }});
            select.trigger(event);
        ''')
        driver.sleep(2)
        driver.execute_script(f'''
            $("#dpiag0").val("{origin_dpi}").trigger("input").trigger("keyup");
            $("#sens1ag0").val("{formatted_sens}").trigger("input").trigger("keyup");
        ''')
        driver.sleep(1)
        
        # Main conversion loop
        while True:
            target_input = input(f"\nEnter the game you want to convert to (or 'q' to quit): ").strip()
            if not target_input:
                continue
            if target_input.lower() in ['q', 'quit', 'exit']:
                print(f"\n{Colors.GREEN}Exiting. Keep aiming high!{Colors.ENDC}")
                break
                
            target_game = select_game_interactively(target_input, options)
            if not target_game:
                continue
                
            print(f"\n{Colors.BLUE}Calculating conversion to {target_game[0]}...{Colors.ENDC}")
            
            # Select target game and trigger calculation
            driver.execute_script(f'''
                var select = $("#g1");
                select.val("{target_game[1]}").trigger("change");
                var event = $.Event("select2:select", {{
                    params: {{ data: {{ id: "{target_game[1]}" }} }}
                }});
                select.trigger(event);
            ''')
            
            # Wait for calculation result text to update and show the target game name
            result_element = driver.find_element(by="css selector", value="#calcresult")
            
            # Poll for up to 5 seconds
            success = False
            for _ in range(50):
                time.sleep(0.1)
                text = result_element.text
                if text and target_game[0].lower()[:15] in text.lower():
                    success = True
                    break
                    
            if not success:
                # If target name isn't fully matched, just grab what we have
                text = result_element.text
                
            # Parse and display results
            cleaned_lines = clean_and_translate(text)
            paired_lines = pair_labels_and_values(cleaned_lines)
            
            # Divide into source and target blocks
            source_block = []
            target_block = []
            in_target = False
            
            for line in paired_lines:
                # Switch to target block when we see target game or its components
                if target_game[0].split(' ')[0].lower() in line.lower() and not in_target:
                    # Make sure it's a header line (doesn't contain label symbols)
                    if ":" not in line:
                        in_target = True
                
                if in_target:
                    target_block.append(line)
                else:
                    source_block.append(line)
                    
            # Beautiful printout
            print(f"\n{Colors.BOLD}{Colors.GREEN}{'=' * 50}{Colors.ENDC}")
            print(f"{Colors.BOLD}[SOURCE] {source_game[0]}{Colors.ENDC}")
            print("-" * 50)
            for line in source_block:
                if ":" in line:
                    label, val = line.split(":", 1)
                    print(f"  {Colors.CYAN}{label.strip()}:{Colors.ENDC} {val.strip()}")
                else:
                    print(f"  {Colors.BOLD}{line.strip()}{Colors.ENDC}")
                    
            print("-" * 50)
            print(f"{Colors.BOLD}[TARGET] {target_game[0]}{Colors.ENDC}")
            print("-" * 50)
            for line in target_block:
                if ":" in line:
                    label, val = line.split(":", 1)
                    print(f"  {Colors.GREEN}{label.strip()}:{Colors.ENDC} {val.strip()}")
                else:
                    print(f"  {Colors.BOLD}{line.strip()}{Colors.ENDC}")
            print(f"{Colors.BOLD}{Colors.GREEN}{'=' * 50}{Colors.ENDC}\n")
            
    finally:
        print(f"{Colors.BLUE}Closing browser session...{Colors.ENDC}")
        driver.quit()

if __name__ == '__main__':
    # Ensure ANSI colors are processed correctly on Windows cmd/powershell
    os.system('')
    main()
