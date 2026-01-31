#!/usr/bin/env python3
"""
Generate example droplet prompts from sizes.json
"""

import json
import random

def load_sizes():
    """Load sizes from sizes.json"""
    with open('sizes.json', 'r') as f:
        data = json.load(f)
    return data['sizes']

def get_size_examples(sizes):
    """Get example sizes of different types"""
    examples = {
        'basic': [],
        'gpu': [],
        'cpu_optimized': [],
        'memory_optimized': [],
        'general_purpose': []
    }
    
    for size in sizes:
        slug = size['slug']
        description = size.get('description', '').lower()
        
        if 'gpu' in slug.lower():
            examples['gpu'].append(size)
        elif 'c-' in slug or 'c2-' in slug or 'c5-' in slug:
            examples['cpu_optimized'].append(size)
        elif 'm-' in slug or 'm3-' in slug or 'm6-' in slug:
            examples['memory_optimized'].append(size)
        elif 'g-' in slug or 'gd-' in slug or 'g6' in slug or 'g5' in slug:
            examples['general_purpose'].append(size)
        elif 's-' in slug and 'basic' in description:
            examples['basic'].append(size)
    
    return examples

def generate_prompts(sizes):
    """Generate example prompts for creating droplets"""
    examples = get_size_examples(sizes)
    
    # Common regions
    regions = ['tor1', 'nyc1', 'sfo3', 'ams3', 'sgp1', 'lon1', 'blr1']
    
    # Common images
    images = ['ubuntu-25-04-x64', 'ubuntu-24-04-x64', 'ubuntu-22-04-x64', 'debian-12-x64']
    
    prompts = []
    
    # Basic droplet prompts
    if examples['basic']:
        size = random.choice(examples['basic'])
        region = random.choice(regions)
        image = random.choice(images)
        prompts.append(
            f"Create a basic droplet named 'web-server' in {region} with {image}. "
            f"I need {size['memory']}MB RAM and {size['vcpus']} vCPU."
        )
        prompts.append(
            f"Set up a {size['slug']} droplet called 'test-server' in {region} with Ubuntu 25.04"
        )
    
    # GPU droplet prompts
    if examples['gpu']:
        gpu_size = examples['gpu'][0]  # Use first GPU option
        region = 'tor1' if 'tor1' in gpu_size.get('regions', []) else (gpu_size.get('regions', [])[0] if gpu_size.get('regions') else 'tor1')
        prompts.append(
            f"Create a GPU droplet named 'ai-training-server' in {region} with Ubuntu 25.04. "
            f"I need {gpu_size['description']} with {gpu_size['memory']//1024}GB RAM."
        )
        prompts.append(
            f"I want a GPU droplet for machine learning. Use {gpu_size['slug']} in Toronto with Ubuntu."
        )
    
    # CPU optimized prompts
    if examples['cpu_optimized']:
        cpu_size = random.choice(examples['cpu_optimized'])
        region = random.choice(regions)
        prompts.append(
            f"Create a CPU-optimized droplet named 'compute-server' in {region} with Ubuntu 25.04. "
            f"I need {cpu_size['vcpus']} vCPUs and {cpu_size['memory']//1024}GB RAM."
        )
    
    # Memory optimized prompts
    if examples['memory_optimized']:
        mem_size = random.choice(examples['memory_optimized'])
        region = random.choice(regions)
        prompts.append(
            f"Set up a memory-optimized droplet called 'database-server' in {region} with Debian 12. "
            f"I need {mem_size['memory']//1024}GB RAM."
        )
    
    # General purpose prompts
    if examples['general_purpose']:
        gp_size = random.choice(examples['general_purpose'])
        region = random.choice(regions)
        prompts.append(
            f"Create a general purpose droplet named 'app-server' in {region} with Ubuntu 24.04. "
            f"I need {gp_size['vcpus']} vCPUs and {gp_size['memory']//1024}GB RAM."
        )
    
    # Simple prompts
    prompts.append("Create a droplet named 'my-server' in Toronto with Ubuntu 25.04")
    prompts.append("I need a basic 4GB server in New York called 'web-app'")
    prompts.append("Set up a GPU droplet in Toronto for AI workloads")
    prompts.append("Create a 2 vCPU, 4GB RAM droplet in Singapore with Ubuntu")
    
    return prompts

def main():
    """Main function"""
    print("Loading sizes from sizes.json...")
    sizes = load_sizes()
    print(f"Loaded {len(sizes)} droplet sizes\n")
    
    print("=" * 70)
    print("EXAMPLE DROPLET PROMPTS")
    print("=" * 70)
    print()
    
    prompts = generate_prompts(sizes)
    
    for i, prompt in enumerate(prompts, 1):
        print(f"{i}. {prompt}")
        print()
    
    print("=" * 70)
    print("\nYou can use these prompts with the NLP parser API:")
    print("POST /create-from-text")
    print('{"user_input": "<prompt>"}')
    print()

if __name__ == "__main__":
    main()


