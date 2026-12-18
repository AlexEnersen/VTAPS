#!/usr/local/bin/python3

from django.shortcuts import render, redirect
import os
import time
from game.forms import IrrigationEntriesForm, FertilizerEntriesForm1, FertilizerEntriesForm2, GameProfileForm, FertilizerInitForm
from .models import GameProfile, FertilizerInit
from teacher.models import Game
from datetime import datetime
import matplotlib.pyplot as plt
import matplotlib
matplotlib.use('agg')
import io
import copy
import json
import zipfile
import boto3
import environ
import watchtower, logging
from .functions.functions import *
from .functions.fileSearch import *
import csv
from django.http import HttpResponseRedirect
from botocore.config import Config
from django.views.decorators.csrf import csrf_protect, csrf_exempt
from django.contrib.auth import logout
from botocore.exceptions import ClientError
import random
import pandas as pd

environment = os.environ['ENV']

secret_name = "S3_Keys"
region_name = "us-east-1"

if environment == 'prod':
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)
    logger.addHandler(watchtower.CloudWatchLogHandler())

try:
    if environment == 'prod':
        session = boto3.session.Session()
        client = session.client(
            service_name='secretsmanager',
            region_name=region_name
        )

        get_secret_value_response = client.get_secret_value(
            SecretId=secret_name
        )
        SECRET_KEY = eval(get_secret_value_response['SecretString'])
        s3_access_key = SECRET_KEY['S3_ACCESS_KEY_ID']
        s3_secret_key = SECRET_KEY['S3_SECRET_ACCESS_KEY']
        
    else:
        env = environ.Env()
        BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        environ.Env.read_env(os.path.join(BASE_DIR, '.env'))
        s3_access_key = env('S3_ACCESS_KEY_ID')
        s3_secret_key = env('S3_SECRET_ACCESS_KEY')

    client_config = Config(
        max_pool_connections=100
    )

    s3 = boto3.client("s3", aws_access_key_id=s3_access_key, aws_secret_access_key=s3_secret_key, config=client_config)
        
except Exception as error:
    if environment == 'prod':
        logger.info('error:', error)
    else:
        print('Error:', error)

FILENAME = 'UNLI1701.MZX'

@csrf_exempt 
@csrf_protect
def runGame(request, game_id=None):

    if game_id != None:
        if not hasattr(request.user, 'student'):
            return redirect("/")
        elif (request.user.student.game != str(game_id)):
            return redirect(f"/game/{request.user.student.game}")

    game_url = f'/game/{game_id}' if game_id is not None else '/game'
    intro_url = game_url + "/intro"

    try:
        if game_id is None:   
            current_id = request.session.get('game_id', None) 
        else:
            current_id = game_id
        game = Game.objects.get(id=current_id)
    except Game.DoesNotExist:
        if game_id is None:
            game = Game()
            game.save()
        else:
            return redirect("/")
        
    context = {'game_url': game_url}

    if request.user.is_authenticated:
        try:
            user = request.user
            print(user)
            context['username'] = user.student.username
        except:
            logout(request)
            return redirect("/")
    else:
        user = None

    context['game_id'] = game_id
    context['game_name'] = game.name

    try:
        gameProfile = GameProfile.objects.get(game=game, user=user)

        if request.method == 'POST':
            if 'week1' in request.POST:
                    fertilizer_init = FertilizerInit(week1 = request.POST['week1'], week6 = request.POST['week6'], week9 = request.POST['week9'], week10 = request.POST['week10'], week12 = request.POST['week12'], week14 = request.POST['week14'], week15 = request.POST['week15'])
                    fertilizer_init.save()
                    gameProfile.fert_id = fertilizer_init.id
                    if not 'back' in request.POST:
                        gameProfile.initialized = True

        if not gameProfile.initialized and gameProfile.init_step == 0:
            hybrid_form = GameProfileForm()
            if hybrid_form.is_valid():
                hybrid_form.save()
            context['hybrid_form'] = hybrid_form

            gameProfile.init_step = 1
            gameProfile.save()
            return render(request, "game/init_hybrid.html", context)

        elif not gameProfile.initialized and gameProfile.init_step == 1:
            if request.method == 'POST':
                gameProfile.hybrid = request.POST['hybrid']
                gameProfile.seeding_rate = request.POST['seeding_rate']
            fert_form = FertilizerInitForm()
            if fert_form.is_valid():
                fert_form.save()
            context['fert_form'] = fert_form
            gameProfile.init_step = 0
            gameProfile.save()
            return render(request, "game/init_fert.html", context)
        
        else:
            if gameProfile.week < 22 and not gameProfile.finished:              ##### NORMAL MODE
            # if gameProfile.week <= 1 and not gameProfile.finished:            ##### FINAL PAGE    DEBUG MODE
                if user != None and gameProfile.week > game.weekLimit:
                    return render(request, "game/caughtup.html", context)
                else:
                    context = weeklySelection(request, gameProfile)
                if context is None:
                    return redirect(game_url)
                elif context is False:
                    context = {}
                    context['game_id'] = game_id
                    context['game_name'] = game.name
                    if user != None:
                        context['username'] = user.student.username
                    return render(request, "game/corrupted.html", context)
                else:
                    context['game_id'] = game_id
                    context['game_name'] = game.name
                    context['intro_url'] = intro_url
                    if user != None:
                        context['username'] = user.student.username
                    return render(request, "game/weekly.html", context)
            else:
                context = finalResults(request, gameProfile)
                if context is None:
                    return redirect(game_url)
                context['game_id'] = game_id
                context['game_name'] = game.name
                if user != None:
                    context['username'] = user.student.username
                return render(request, "game/final.html", context)
    except GameProfile.DoesNotExist:
        if game_id == None:
            return redirect("/game/intro")
        else:
            return redirect(f"/game/{game_id}/intro")
    
def intro(request, game_id=None):    
    context = {}
    context['game_url'] = f'/game/{game_id}' if game_id is not None else '/game'
    
    if request.user.is_authenticated:
        try:
            user = request.user
            context['username'] = user.student.username
        except:
            logout(request)
            return redirect("/")
    else:
        user = None

    try:
        if game_id is None:   
            current_id = request.session.get('game_id', None) 
        else:
            current_id = game_id
        game = Game.objects.get(id=current_id)
    except:
        if game_id is None:
            game = Game()
            game.save() 

    try:
        if game_id is None:
            current_id = request.session.get("game_id", None)
        else:
            current_id = game_id   
        gameProfile = GameProfile.objects.get(game=game, user=user)
    except GameProfile.DoesNotExist:
        gameProfile = GameProfile(game=game, user=user)
        gameProfile.save()


    context['irrigation_cost'] = game.irrigationCost
    context['nitrogen_cost'] = game.nitrogenCost
    context['other_costs'] = game.otherCosts

    if game_id is None:
        request.session['game_id'] = game.id
    return render(request, "game/intro.html", context)


def weeklySelection(request, game):   
    context = {}
    gamePath = f"id-{game.id}"
            
    gameInputs = {}

    filename = FILENAME

    with open(f'mzx_files/cleaned/{filename}', 'r') as f:
        gameInputs['MZX_content'] = f.read().split("\n")
        gameInputs['MZX_name'] = filename

    start_date = str(int(getDate(gameInputs['MZX_content'])))
    start_day = int(start_date[len(start_date) - 3:])
    date = str(int(start_date) + (((game.week-1)) * 7))

    context = {}
    fert_entry = -1
    
    if request.method == "POST":
        if game.week == 0:


            game.waterLimit = game.game.waterLimit
            gameInputs['MZX_content'] = setHybrid(gameInputs['MZX_content'], game.hybrid)

            gameInputs['MZX_content'] = setSeedingRate(gameInputs['MZX_content'], game.seeding_rate)
            gameInputs['WTH_name'] = "NEME2001.WTH"

            weatherFile = game.game.weatherFile
            try:          
                buffer = io.BytesIO()
                s3.download_fileobj('vtapsweatherbucket', weatherFile, buffer)
                buffer.seek(0)

                count = 0
                with zipfile.ZipFile(buffer) as zipFile:
                    for name in zipFile.namelist():
                        if name == "weather.txt":
                            weatherContents = zipFile.read(name).decode('utf-8').split("\n")
                            count += 1
                        elif name == "forecast.txt":
                            forecastContents = zipFile.read(name).decode('utf-8').split("\n")
                            count += 1
                
                if count < 2:
                    raise
                else:
                    # gameInputs['WTH_content'] = changeWeatherYear(weatherContents, 2020)
                    weatherContents[3] = "  " + weatherContents[3]
                    gameInputs['WTH_content'] = weatherContents
                    gameInputs['forecast_content'] = forecastContents
                

            except Exception as error:
                if environment == 'prod':
                    logger.info(error)
                print('WEATHER FILES NOT FOUND:', error)
                file = open(f"weather_files/{weatherFile}")
                fileContents = file.read().split("\n")
                gameInputs['WTH_content'] = changeWeatherYear(fileContents, 2020)
                gameInputs['forecast_content'] = forecastWeather(gameInputs["WTH_content"]).split("\n")
                file.close()


            game.week = game.game.initWeek

            fert_init = FertilizerInit.objects.get(id=game.fert_id)
            if game.week > 1:
                game.weekly_fertilizer.append(fert_init.week1)
                gameInputs['MZX_content'] = addFertilizer(gameInputs['MZX_content'], fert_init.week1, [], int(date) + (1*7), game.game.waterNitrates)
            if game.week > 6:
                game.weekly_fertilizer.append(fert_init.week6)
                gameInputs['MZX_content'] = addFertilizer(gameInputs['MZX_content'], fert_init.week6, [], int(date) + (6*7), game.game.waterNitrates)
            if game.week > 9:
                game.weekly_fertilizer.append(fert_init.week9)
                gameInputs['MZX_content'] = addFertilizer(gameInputs['MZX_content'], fert_init.week9, [], int(date) + (9*7), game.game.waterNitrates)
                gameInputs['MZX_content'] = addIrrigation(gameInputs['MZX_content'], [0], fert_init.week9, int(date) + (9*7), 9)
            if game.week > 10:
                game.weekly_fertilizer.append(fert_init.week10)
                gameInputs['MZX_content'] = addFertilizer(gameInputs['MZX_content'], fert_init.week10, [], int(date) + (10*7), game.game.waterNitrates)
                gameInputs['MZX_content'] = addIrrigation(gameInputs['MZX_content'], [0], fert_init.week10, int(date) + (10*7), 10)
            if game.week > 12:
                game.weekly_fertilizer.append(fert_init.week12)
                gameInputs['MZX_content'] = addFertilizer(gameInputs['MZX_content'], fert_init.week12, [], int(date) + (12*7), game.game.waterNitrates)
                gameInputs['MZX_content'] = addIrrigation(gameInputs['MZX_content'], [0], fert_init.week12, int(date) + (12*7), 12)
            if game.week > 14:
                game.weekly_fertilizer.append(fert_init.week14)
                gameInputs['MZX_content'] = addFertilizer(gameInputs['MZX_content'], fert_init.week14, [], int(date) + (14*7), game.game.waterNitrates)
                gameInputs['MZX_content'] = addIrrigation(gameInputs['MZX_content'], [0], fert_init.week14, int(date) + (14*7), 14)
            if game.week > 15:
                game.weekly_fertilizer.append(fert_init.week15)
                gameInputs['MZX_content'] = addFertilizer(gameInputs['MZX_content'], fert_init.week15, [], int(date) + (15*7), game.game.waterNitrates)
                gameInputs['MZX_content'] = addIrrigation(gameInputs['MZX_content'], [0], fert_init.week15, int(date) + (15*7), 15)

            
            
            uploadInputs(gameInputs, gamePath)
            game.initialized = True
            gameInputs = downloadInputs(gamePath)
            computeDSSAT(game.hybrid, gameInputs, gamePath)

        else:
            game.computing = True
            gameInputs = downloadInputs(gamePath)

            fertilizerQuantity = request.POST.get('fertilizer')
            irrigationQuantity = getIrrigation(request)
            
            waterLimit = game.waterLimit
            if fertilizerQuantity is not None:
                fertigation = float(fertilizerQuantity) * 0.01
            else:
                fertigation = 0
            if waterLimit != "unlimited":
                waterLimit = float(waterLimit)

                if game.week > 6 and fertilizerQuantity is not None:
                    diff = waterLimit - fertigation
                    if diff < 0:
                        fertigation = waterLimit
                        fertilizerQuantity = waterLimit * 100
                        diff = 0
                    waterLimit = diff
                

                for index, irr in enumerate(irrigationQuantity):
                    if irr == None:
                        irrigationQuantity[index] = 0
                        continue
                    diff = waterLimit - float(irr)
                    if diff < 0:
                        irrigationQuantity[index] = waterLimit
                        diff = 0
                    waterLimit = diff
                game.waterLimit = str(waterLimit)
            
            gameInputs['MZX_content'] = addFertilizer(gameInputs['MZX_content'], fertilizerQuantity, irrigationQuantity, int(date), game.game.waterNitrates)
            gameInputs['MZX_content'] = addIrrigation(gameInputs['MZX_content'], irrigationQuantity, fertilizerQuantity, int(date), game.week)
            
            computeDSSAT(game.hybrid, gameInputs, gamePath)

            nextDate = str(int(date)+7)

        # if game.week > 0:
            gameOutputs = downloadOutputs(gamePath)
            if gameOutputs is not False and 'OOV_content' in gameOutputs:
                projectedYield = getFinalYield(gameOutputs)
                game.projected_yields.append(projectedYield)

                nitrogen_leaching = getNitrogenLeaching(nextDate, start_day, gameOutputs)
                game.nitrogen_leaching_array.append(nitrogen_leaching)
                game.nitrogen_leaching = nitrogen_leaching
                        
                createSimulatedGame(date, game, gamePath, gameInputs)

                gameOutputsSimulated = downloadOutputs(gamePath + "_simulated")
                
                trueUptake = getNitrogenUptake(date, gameOutputs)
                simulatedNUptake = getNitrogenUptake(date, gameOutputsSimulated)

                game.nitrogen_uptake = trueUptake
                
                if simulatedNUptake > 0:
                    nitrogen_sufficiency = round((trueUptake / simulatedNUptake) * 100, 0)
                    if nitrogen_sufficiency > 100:
                        nitrogen_sufficiency = 100
                    game.nitrogen_sufficiency = nitrogen_sufficiency
                    game.nitrogen_sufficiency_array.append(nitrogen_sufficiency)
                else:
                    game.nitrogen_sufficiency = 100
                    game.nitrogen_sufficiency_array.append(100)

            # irrigationQuantity = getIrrigation(request)
            game.monday_irrigation.append(irrigationQuantity[0])
            game.thursday_irrigation.append(irrigationQuantity[1])
            if request.POST.get('fertilizer') != None:
                game.weekly_fertilizer.append(fertilizerQuantity)
                if game.week > 6:
                    game.fertigation.append(fertigation)
                # game.weekly_fertilizer.append(request.POST.get('fertilizer'))

            game.et_array.append(sum(getHistory(str(int(date)+7), start_day, gameInputs, gameOutputs, game.weekly_fertilizer)['recentHistory']['et']))
            game.week += 1

        game.save()
        return None

    gameInputs = downloadInputs(gamePath)

    gameOutputs = downloadOutputs(gamePath)

    if gameOutputs is False:
        computeDSSAT(game.hybrid, gameInputs, gamePath)
        time.sleep(5)
        return None
    elif len(gameOutputs) == 0:
        computeDSSAT(game.hybrid, gameInputs, gamePath)
        gameOutputs = downloadOutputs(gamePath)
        if len(gameOutputs) == 0:
            return False

    historyDict = getHistory(date, start_day, gameInputs, gameOutputs, game.weekly_fertilizer)
    history = historyDict['history']
    recentHistory = historyDict['recentHistory']


    if game.week > game.game.initWeek:
        game.computing = False
        game.save()
        context['aquaspy_graph'] = plotAquaSpy(date, start_day, gameInputs, gameOutputs, game.weekly_fertilizer)[0]
        context['root_depth_graph'] = plotOneAttribute(date, start_day, gameOutputs['OPG_content'], 'RDPD', 'Inches (in)', 'Root Depth')
        context['growth_stage_graph'] = plotOneAttribute(date, start_day, gameOutputs['OPG_content'], 'GSTD', 'Stage', 'Growth Stage')
        context['nitrogen_stress_graph'] = plotOneAttribute(date, start_day, gameOutputs['NiBal_content'], 'RLCH', 'Nitrate Leached (lbs/ac)', 'Nitrate Leaching')
        context['water_layer_graph'] = plotWaterLayers(date, start_day, gameOutputs)

        simulatedGamePath = gamePath + "_simulated"

        if not checkBucket(simulatedGamePath):
            createSimulatedGame(date, game, gamePath, gameInputs)

        gameOutputsSimulated = downloadOutputs(simulatedGamePath)

        simulatedNUptake = getNitrogenUptake(date, gameOutputsSimulated)

        if len(game.nitrogen_sufficiency_array) == 0:
            game.nitrogen_sufficiency_array = [100]
        
        if simulatedNUptake > 0:
            context['nitrogen_sufficiency'] = game.nitrogen_sufficiency_array[-1]
        else:
            context['nitrogen_sufficiency'] = -1

    context['gdu'] = getGDU(date, gameOutputs)
    context['src'] = 'none'

    if context['gdu'] == 'VE':
        context['src'] = "../static/images/growthstages/V-TAPS VE.jpg"
    elif context['gdu'] == 'V1':
        context['src'] = "../static/images/growthstages/V-TAPS V1.jpeg"
    elif context['gdu'] == 'V2':
        context['src'] = "../static/images/growthstages/V-TAPS V2.jpeg"
    elif context['gdu'] == 'V3':
        context['src'] = "../static/images/growthstages/V-TAPS V3.jpeg"
    elif context['gdu'] == 'V4':
        context['src'] = "../static/images/growthstages/V-TAPS V4.jpeg"
    elif context['gdu'] == 'V6':
        context['src'] = "../static/images/growthstages/V-TAPS V6.jpeg"
    elif context['gdu'] == 'V9':
        context['src'] = "../static/images/growthstages/V-TAPS V9.jpg"
    elif context['gdu'] == 'V12':
        context['src'] = "../static/images/growthstages/V-TAPS V12.jpg"
    elif context['gdu'] == 'V14':
        context['src'] = "../static/images/growthstages/V-TAPS V14.jpg"
    elif context['gdu'] == 'V17':
        context['src'] = "../static/images/growthstages/V-TAPS V17.jpg"
    elif context['gdu'] == 'VT':
        context['src'] = "../static/images/growthstages/V-TAPS VT.jpg"
    elif context['gdu'] == 'R1':
        context['src'] = "../static/images/growthstages/V-TAPS R1.jpg"
    elif context['gdu'] == 'R2':
        context['src'] = "../static/images/growthstages/V-TAPS R2.jpeg"
    elif context['gdu'] == 'R3':
        context['src'] = "../static/images/growthstages/V-TAPS R3.jpg"
    elif context['gdu'] == 'R4':
        context['src'] = "../static/images/growthstages/V-TAPS R4.jpeg"
    elif context['gdu'] == 'R5':
        context['src'] = "../static/images/growthstages/V-TAPS R5.jpg"
    elif context['gdu'] == 'R6':
        context['src'] = "../static/images/growthstages/V-TAPS R6.jpg"

    context['weekly_rain'] = round(sum(recentHistory['rain']), 2)
    context['total_rain'] = round(sum(history['rain']), 2)
    context['weekly_et'] = round(sum(recentHistory['et']), 2)
    context['total_et'] = round(sum(history['et']), 2)
    context['weekly_irr'] = round(sum(recentHistory['irr']), 2)
    context['total_irr'] = round(sum(history['irr']), 2)
    context['weekly_fert'] = round(sum(recentHistory['fert']), 2)
    context['total_fert'] = round(sum(history['fert']), 2)
    context['weekly_nitrates'] = round(sum(recentHistory['nitrates']), 2)
    context['total_nitrates'] = round(sum(history['nitrates']), 2)
    context['weekly_Nleach'] = round(sum(recentHistory['Nleach']), 2)
    context['total_Nleach'] = round(sum(history['Nleach']), 2)
    context['water_limit'] = game.waterLimit if game.waterLimit == 'unlimited' else float(game.waterLimit)
        

    context['week'] = game.week
    context['initWeek'] = game.game.initWeek
    context['corn_price'] = game.cornPrice

    iform = IrrigationEntriesForm()
    if iform.is_valid():
        iform.save()
    context['iform'] = iform

    fert_init = FertilizerInit.objects.get(id=game.fert_id)
    fert_entry = fert_init.week1 if game.week == 1 else fert_init.week6 if game.week == 6 else fert_init.week9 if game.week == 9 else fert_init.week10 if game.week == 10 else fert_init.week12 if game.week == 12 else fert_init.week14 if game.week == 14 else fert_init.week15 if game.week == 15 else 0
    context['fert_entry'] = fert_entry
    
    fform = FertilizerEntriesForm1(initial = {'fertilizer': fert_entry}) if game.week <= 6 else FertilizerEntriesForm2(initial = {'fertilizer': fert_entry})
    if fform.is_valid():
        fform.save()
    context['fform'] = fform


    context['weather'] = getWeather(date, gameInputs)

    total_irrigation_cost = getTotalIrrigationCost(gameInputs['MZX_content'], date, game.game.irrigationCost)
    total_fertilizer_cost = getTotalFertilizerCost(game.weekly_fertilizer, date, game.game.nitrogenCost)

    context['seed_cost'] = round(getSeedCost(game.hybrid, game.seeding_rate), 2)
    context['irr_cost'] = round(total_irrigation_cost, 2)
    context['fert_cost'] = round(total_fertilizer_cost, 2)
    context['other_costs'] = round(game.game.otherCosts, 2)

    context['total_cost'] = round(context['seed_cost'] + context['irr_cost'] + context['fert_cost'] + float(context['other_costs']), 2)
    game.total_cost = context['total_cost']

    game.save()
    context['bushel_cost'] = round(context['total_cost']/230, 2)

    context['rainfall_explainer'] = "Rainfall: Amount of rainfall received during each period."
    context['evapotranspiration_explainer'] = "Evapotranspiration: Amount of crop water use or evapotranspiration (evaporation from the soil and leaf surfaces and water transpired through the plant) during each period. A typical irrigated corn crop uses 24-26 inches of ET per year."
    context['irrigation_explainer'] = "Irrigation: Amount of irrigation water applied including fertigation irrigation applications."
    context['fertilizer_explainer'] = "Fertilizer: Amount of nitrogen applied during at plant, sidedress and fertigation applications."
    context['water_nitrate_explainer'] = "Water Nitrates: Amount of nitrogen in the irrigation water calculated by multiplying the constant 0.23 times the parts per million (ppm) nitrates in the irrigation water times the inches applied."
    context['nitrogen_leach_explainer'] = "Nitrogen Leached: Estimated pounds of nitrogen leached. Water that drains below the root zone typically carries 9 pounds of nitrogen per inch."
    context['nitrogen_sufficiency_index_explainer'] = "Nitrogen Sufficiency Index: Nitrogen Sufficiency Index will be calculated beginning in week 5 once the crop canopy is more developed. For the V-TAPS program it is calculated as the amount of nitrogen taken up by the plant for the participants simulation divided by the amount of nitrogen taken up by the plant on a fully fertilized and fully irrigated plot, then multiplied by 100 to give a percent. The V-TAPS NSI is designed to simulate a Nitrogen Sufficiency Index from a canopy reflectance sensor or drone/satellite imagery that triggers additional nitrogen applications once the NSI drops below 95%."
    context['growth_stage_explainer'] = "Growth Stage: Insert growth stage pictures"
    context['seed_cost_explainer'] = "Seed Cost: The cost per bag of seed was included with the Hybrid name. Seed cost is calculated by diving the cost per bag by 80,000 seeds in a bag and multiplying the result by the selected seeding rate."
    context['irrigation_cost_explainer'] = f"Irrigation Cost: Calculated by multiplying the inches applied by ${game.game.irrigationCost:.2f} per acre inch."
    context['fertilizer_cost_explainer'] = f"Fertilizer Cost: Calculated by multiplying the pounds of nitrogen applied by ${game.game.nitrogenCost:.2f} per pound and adding the application costs for At Plant and Sidedress @ $8.50 per acre and $1.25 per acre for fertigation applications."
    context['other_costs_explainer'] = "Other Costs: Other costs included in the Crop Budget accessible from the Introduction page include cost such as herbicide, insecticide, planting, harvesting, cash rent/return or owned investments, overhead and interest on operating funds."
    context['cost_per_bushel_explainer'] = "Cost Per Bushel: Calculated as total cost divided by the Average Production History (APH) yield."
    context['profit_per_acre_explainer'] = "Profit Per Acre: Calculated as profit/loss per bushel times ending yield."
    
    context['soil_water_by_depth_explainer'] = "Soil Water by Depth Graph: The soil water by depth graph shows how the soil water changes over time at various soil water depths. As the crop uses water for transpiration, the soil water declines. Increases or spikes shows when irrigation water or rainfall has entered the soil at that depth. Watching the soil water at various depths can give you an indication of where the plant is using water from and how far a rainfall or irrigation events refills (or penetrates) the soil."
    context['root_depth_explainer'] = "Root Depth Graph: The Root depth graph shows how far down the active root zone has progressed as the season progresses."
    context['cumulative_soil_water_explainer'] = "Cumulative Soil Water Graph: The Black line represents the daily soil water level. The Blue area represents the optimal soil water level to maintain top yields and limit deep percolation. The top of the Blue area represents field capacity. The bottom of the Blue area represents 50% of the total available water (field capacity minus permanent wilting point). If the Black line moves above the Blue area, the soil is above field capacity and gravity causes water to drain below the rootzone. If the Black line moves below the Blue area, the corn plants may be experiencing water stress that could lead to reduced yields. The nitrogen application bars (brown color) shows when nitrogen was applied which can help visualize then nitrogen leaching occurs (when nitrogen is available and the soil is above field capacity)."
    context['nitrate_leaching_explainer'] = "Nitrate Leaching Graph: Nitrogen leaching is calculated by the DSSAT crop simulation model. Research has shown that if nitrogen is available in the soil and water leaches below the root zone it can take 9 pounds of nitrogen per inch of drainage with it."        

    return context

def finalResults(request, gameProfile):

    context = {}
    gamePath = f"id-{gameProfile.id}"
    
    gameInputs = downloadInputs(gamePath)
    gameOutputs = downloadOutputs(gamePath)
    if gameOutputs is False:
        computeDSSAT(gameProfile.hybrid, gameInputs, gamePath)
        return None

    # with open("output.txt", "w") as file:
    #     json.dump(gameInputs, file, indent=4)
    #     json.dump(gameOutputs, file, indent=4)

    start_date = str(int(getDate(gameInputs['MZX_content'])))
    start_day = int(str(start_date)[len(str(start_date)) - 3:])
    date = str(int(start_date) + (gameProfile.week * 7))

    total_irrigation_cost = round(getTotalIrrigationCost(gameInputs['MZX_content'], date, gameProfile.game.irrigationCost), 2)
    total_fertilizer_cost = round(getTotalFertilizerCost(gameProfile.weekly_fertilizer, date, gameProfile.game.nitrogenCost), 2)

    context['seed_cost'] = round(getSeedCost(gameProfile.hybrid, gameProfile.seeding_rate), 2)
    context['irr_cost'] = total_irrigation_cost
    context['fert_cost'] = total_fertilizer_cost
    context['other_costs'] = round(742, 2)
    context['total_cost'] = round(context['seed_cost'] + context['irr_cost'] + context['fert_cost'] + context['other_costs'], 2)

    finalYield = getFinalYield(gameOutputs)
    if not gameProfile.finished:
        gameProfile.projected_yields.append(finalYield)
        gameProfile.finished = True
    history = getHistory(date, start_day, gameInputs, gameOutputs, gameProfile.weekly_fertilizer)['history']

    context['bushel_cost'] = round(context['total_cost']/finalYield, 2)
    context['yield'] = finalYield
    context['hybrid'] = " ".join(gameProfile.hybrid.split(" ")[1:])
    
    context['aquaspy_graph'], yAxis = plotAquaSpy(date, start_day, gameInputs, gameOutputs, gameProfile.weekly_fertilizer)
    # context['nitrogen_stress_graph'] = plotOneAttribute(date, start_day, gameOutputs['OPG_content'], 'NSTD', 'N Stress', 'Nitrogen Stress')
    context['nitrogen_leaching_graph'] = plotOneAttribute(date, start_day, gameOutputs['NiBal_content'], 'RLCH', 'Nitrate Leached (lbs/a)', 'Nitrate Leaching')


    ### CONTROL GAME
    controlGameInputs = gameInputs.copy()
    with open(f"mzx_files/cleaned/{controlGameInputs['MZX_name']}", 'r') as f:
        controlGameInputs['MZX_content'] = f.read().split("\n")
    controlGameInputs['MZX_content'] = setHybrid(controlGameInputs['MZX_content'], gameProfile.hybrid)
    controlGameInputs['MZX_content'] = setSeedingRate(controlGameInputs['MZX_content'], gameProfile.seeding_rate)
 
    controlGamePath = gamePath + 'control'
     
    if checkBucket(controlGamePath) is False:
        computeDSSAT(gameProfile.hybrid, controlGameInputs, controlGamePath)
    controlGameOutputs = downloadOutputs(controlGamePath)



    totalFert = max(sum(history['fert']), 1)
    totalIrr = max(sum(history['irr']), 1)
    totalET = max(sum(history['et']), 1)
    n_uptake = round(getNitrogenUptake(date, gameOutputs), 1)
    gameProfile.nitrogen_uptake = n_uptake

    context['NSufficiency'] = gameProfile.nitrogen_sufficiency
    context['NUE'] = round(totalFert / finalYield, 2)
    # context['NUE'] = round((getNitrogenUptake(date, gameOutputs) / totalFert) * 100, 0)
    context['WUE'] = round(finalYield / totalET, 1)
    context['WP'] = round(finalYield / totalIrr, 1)

    gameProfile.nitrogenUseEfficiency = context['NUE']
    gameProfile.waterUseEfficiency = context["WUE"]
    gameProfile.waterProductivity = context['WP']

    context['NLeaching'] = round(getNitrogenLeaching(date, start_day, gameOutputs), 2)
    gameProfile.nitrogen_leaching_array.append(context['NLeaching'])
    gameProfile.nitrogen_leaching = context['NLeaching']

    context['irr_amount'] = sum(history['irr'])
    context['fert_amount'] = sum(history['fert'])
    context['nitrate_amount'] = sum(history['nitrates'])
    context['et_amount'] = sum(history['et'])
    context['rain_amount'] = sum(history['rain'])
    
    context['corn_price'] = gameProfile.cornPrice
    context['profit'] = context['corn_price'] - context['bushel_cost']
    context['profit_per_acre'] = context['profit']  * context['yield']
    gameProfile.profit = context['profit_per_acre']

    controlYield = getFinalYield(controlGameOutputs)
    context['yield_vs_et'] = round((finalYield - controlYield)/sum(history['et']), 1)
    gameProfile.yield_vs_et = context['yield_vs_et']

    gameProfile.save()

    csv = createCSV(context['irr_amount'], context['fert_amount'], context['yield'], context['bushel_cost'], context['PFP'], context['NLeaching'], context['yield_vs_et'], gameProfile, history['et'])
    s3.put_object(
        Bucket="finalresultsbucket",
        Key=f"{gamePath}/final_summary.csv",
        Body=csv,
        ContentType="text/csv",
        ContentDisposition=f'attachment; filename="vtaps_game_{gameProfile.id}_summary.csv"',
    )

    context['url'] = '/game/download' if request.user == None else f'/game/download/{gameProfile.id}'
    
    context['rainfall_explainer'] = "Rainfall: Amount of rainfall received during each period."
    context['et_explainer'] = "Total ET: Amount of crop water use or evapotranspiration (evaporation from the soil and leaf surfaces and water transpired through the plant) during each period. A typical irrigated corn crop uses 24-26 inches of ET per year."
    context['irrigation_explainer'] = "Total Irrigation: Amount of irrigation water applied including fertigation irrigation applications."
    context['nitrogen_explainer'] = "Total Nitrogen: Amount of nitrogen applied during at plant, sidedress and fertigation applications."
    context['water_nitrate_explainer'] = "Water Nitrates: Amount of nitrogen in the irrigation water calculated by multiplying the constant 0.23 times the parts per million (ppm) nitrates in the irrigation water times the inches applied."
    context['nitrogen_leached_explainer'] = "Nitrogen Leached: Estimated pounds of nitrogen leached. Water that drains below the root zone typically carries 9 pounds of nitrogen per inch."
    context['seed_cost_explainer'] = "Seed Cost: The cost per bag of seed was included with the Hybrid name. Seed cost is calculated by diving the cost per bag by 80,000 seeds in a bag and multiplying the result by the selected seeding rate."
    context['irrigation_cost_explainer'] = f"Irrigation Cost: Calculated by multiplying the inches applied by ${gameProfile.game.irrigationCost:.2f} per acre inch."
    context['fertilizer_cost_explainer'] = f"Fertilizer Cost: Calculated by multiplying the pounds of nitrogen applied by ${gameProfile.game.nitrogenCost:.2f} per pound and adding the application costs for At Plant and Sidedress @ $8.50 per acre and $1.25 per acre for fertigation applications."
    context['other_costs_explainer'] = "Other Costs: Other costs included in the Crop Budget accessible from the Introduction page include cost such as herbicide, insecticide, planting, harvesting, cash rent/return or owned investments, overhead and interest on operating funds."
    context['cost_per_bushel_explainer'] = "Cost Per Bushel: Calculated as total cost divided by ending yield."
    context['profit_explainer'] = "Profit: Calculated as Corn price minus Cost Per Bushel."
    context['profit_per_acre_explainer'] = "Profit Per Acre: Calculated as profit/loss per bushel times ending yield."
    context['NUE_explainer'] = "Nitrogen Use Efficiency: Calculated as pounds of nitrogen fertilizer applied divided by ending yield. Recent advances in precision nitrogen application have allowed farmers to have a NUE of 0.6 lbs. N/bu or lower. As with any efficiency calculation, having the lowest efficiency is usually not a good indication of profitability. Rather top yields that are efficiently managed are desired to optimize profitability."
    context['yield_vs_et_explainer'] = "Yield vs. ET: is calculated by dividing actual yield by the amount of ET for the season. In practical terms, this can be calculated by taking irrigated yield minus dryland yield and dividing by irrigation application. A Yield vs. ET goal should be 11-15 bushels per inch of water consumed."

    context['cumulative_soil_water_explainer'] = "Cumulative Soil Water Graph: The Black line represents the daily soil water level. The Blue area represents the optimal soil water level to maintain top yields and limit deep percolation. The top of the Blue area represents field capacity. The bottom of the Blue area represents 50% of the total available water (field capacity minus permanent wilting point). If the Black line moves above the Blue area, the soil is above field capacity and gravity causes water to drain below the rootzone. If the Black line moves below the Blue area, the corn plants may be experiencing water stress that could lead to reduced yields. The nitrogen application bars (brown color) shows when nitrogen was applied which can help visualize then nitrogen leaching occurs (when nitrogen is available and the soil is above field capacity)."
    context['nitrate_leaching_explainer'] = "Nitrate Leaching Graph: Nitrogen leaching is calculated by the DSSAT crop simulation model. Research has shown that if nitrogen is available in the soil and water leaches below the root zone it can take 9 pounds of nitrogen per inch of drainage with it."        

    return context

def downloadResults(request, game_id=None):      
    gamePath = f"id-{game_id}"
    key = f"{gamePath}/final_summary.csv"

    presigned = s3.generate_presigned_url(
        ClientMethod="get_object",
        Params={"Bucket": "finalresultsbucket", "Key": key},
        ExpiresIn=60
    )
    return HttpResponseRedirect(presigned)

    
def getDate(text):
    onDate = False
    for line in text:
        if (line.startswith("@P PDATE")):
            onDate = True
        elif (onDate):
            onDate = False
            lineItems = line.split()
            return lineItems[1]
        
def getIrrigation(request):
    monday = request.POST.get('monday')
    thursday = request.POST.get('thursday')

    if monday == None:
        monday = 0
    if thursday == None:
        thursday = 0

    return [monday, thursday]
        
def addIrrigation(text, irrigationQuantity, fertilizerQuantity, date, week):
    onIrrigation = False

    irrigationLines = []

    for index, quantity in enumerate(irrigationQuantity):
        quantity = float(quantity)
        if index == 0 and week > 6:
            quantity += (float(fertilizerQuantity if fertilizerQuantity else 0) * 0.01)
        if quantity > 0:
            quantity = inchesToMM(quantity)
            beforeSpaces = " " * (6 - len(quantity))
            if index == 0:
                newString = " 1 %s IR004%s%s" % (date, beforeSpaces, quantity)
            elif index == 1:
                newString = " 1 %s IR004%s%s" % (date+3, beforeSpaces, quantity)
            irrigationLines.append(newString)

    for i, line in enumerate(text):
        if (line.startswith("@I")):
            onIrrigation = True
        

        if (onIrrigation and line == ""):
            for j, line in enumerate(irrigationLines):
                text.insert(i+j, line)
            return text
    return text

def getTotalIrrigationCost(text, date, irrigationCost):
    onIrrigation = False
    totalIrrigationCost = 0

    for line in text:
        lines = list(filter(None, line.strip("\n").split(" ")))
        if (len(lines) < 4):
            if (onIrrigation):
                break
            else:
                continue

        if (onIrrigation):
            if (lines[0].startswith("*") or lines[0].startswith("@")):
                break
            else:
                totalIrrigationCost += mmToInches(float(lines[3])) * irrigationCost

        if (lines[3] == "IRVAL"):
            onIrrigation = True

    return totalIrrigationCost

        
def addFertilizer(text, fertilizerQuantity, irrigationQuantity, date, nitratePPM):

    onFertilizer = False


    for i, line in enumerate(text):
        if (line.startswith("@F")):
            onFertilizer = True
        if (onFertilizer and line == ""):
            if fertilizerQuantity is not None:
                fertilizerQuantity = round(float(fertilizerQuantity) * 1.12085)
                beforeSpaces = " " * (6-len(str(fertilizerQuantity)))
                newString = " 1 %s FE036 AP004     3%s%s     0     0     0     0   -99 -99" % (str(date), beforeSpaces, fertilizerQuantity)
                text.insert(i, newString)
                i = i+1
            for index, irr in enumerate(irrigationQuantity):
                fertValue = round(float(irr) * 0.23 * nitratePPM, 2)
                beforeSpaces = " " * (6-len(str(fertValue)))
                newString = " 1 %s FE036 AP004     3%s%s     0     0     0     0   -99 1" % (str(date+(3*index)), beforeSpaces, fertValue)
                text.insert(i+(index), newString)
            onFertilizer = False\
            
            return text
    

def getTotalFertilizerCost(weeklyFertilizer, date, fertilizerCost):
    totalFertilizerCost = 0

    for index, fertilizer in enumerate(weeklyFertilizer):
        if (index == 0 or index == 1):
            totalFertilizerCost += (fertilizer * fertilizerCost) + 8.50
        else:
            totalFertilizerCost += (fertilizer * fertilizerCost) + 1.25

    return totalFertilizerCost

def getNitrogenLeaching(date, start_day, gameOutputs):
    day = int(date[len(date) - 3:])
    totalLeaching = 0
    for line in gameOutputs['NiBal_content']:

        items = list(filter(None, line.strip("\n").split(" ")))
        if len(items) == 0 or not items[0].isdigit():
            continue
        
        currDay = int(items[1])
        
        if currDay < int(start_day):
            continue
        elif currDay >= int(day) or len(items) < 14:
            break
        else:
            totalLeaching += float(items[13])*0.892
    
    return totalLeaching
            

        
def getWeather(date, gameInputs):
    dateFound = False
    weatherInfo = []

    day = int(date[len(date) - 3:])


    try:
        for line in gameInputs['forecast_content']:
            items = list(filter(None, line.split(" ")))
            items = [x for x in items if x]
            
            weatherDay = items[0][len(items[0]) - 3:]

            if weatherDay == str(int(day)):
                dateFound = True

            if dateFound:
                weatherDateConversion = "\n" + datetime.strptime("2025-" + weatherDay, "%Y-%j").strftime("%m-%d")
                if (int(weatherDay) - int(day)) == 0:
                    weatherDateConversion = "Monday: " + weatherDateConversion
                elif (int(weatherDay) - int(day)) == 1:
                    weatherDateConversion = "Tuesday: " + weatherDateConversion
                elif (int(weatherDay) - int(day)) == 2:
                    weatherDateConversion = "Wednesday: " + weatherDateConversion
                elif (int(weatherDay) - int(day)) == 3:
                    weatherDateConversion = "Thursday: " + weatherDateConversion
                elif (int(weatherDay) - int(day)) == 4:
                    weatherDateConversion = "Friday: " + weatherDateConversion
                elif (int(weatherDay) - int(day)) == 5:
                    weatherDateConversion = "Saturday: " + weatherDateConversion
                elif (int(weatherDay) - int(day)) == 6:
                    weatherDateConversion = "Sunday: " + weatherDateConversion

                rainQuant = mmToInches(float(items[4]))
                if rainQuant < 0:
                    rainQuant = 0
                
                weatherData = {"day": weatherDateConversion, "tHigh": round((float(items[2]) * (9/5)) + 32, 1), "tLow": round((float(items[3]) * (9/5)) + 32, 1), "pRain": rainQuant}
                weatherInfo.append(weatherData)

                if int(weatherDay) - int(day) >= 6:
                    dateFound = False
                    return weatherInfo
    
    except Exception as error:
        if environment == 'prod':
            logger.info(error)
        else:
            print('getWeather error:', error)

def mmToInches(mm):
    inches = round(float(0.0393701 * mm), 2)
    return inches

def inchesToMM(inches):
    mm = round(float(25.4 * inches), 1)
    return str(mm)

def plotOneAttribute(date, start_day, content, attribute, yaxis, title):

    day = int(date[len(date) - 3:])
    
    readingStress = False

    days = []
    attribute_values = []
    index = -1

    for line in content:
        items = list(filter(None, line.split(" ")))
        if len(items) <= 3 and not readingStress:
            continue
        elif (readingStress and len(items) <= 1) or (readingStress and int(items[1]) > day-1):
            break
        elif len(items) > 3 and not readingStress:
            if (items[0] == "@YEAR"):
                index = items.index(attribute)
                readingStress = True
        elif len(items) > 1 and readingStress and index > -1 and int(items[1]) >= int(start_day):
            adjusted_day = int(items[1]) - start_day
            days.append(int(adjusted_day))
            if attribute == "RDPD":
                attribute_values.append(mmToInches(float(items[index]) * 1000))
            elif attribute == 'RLCH':
                attribute_values.append(float(items[index]) * 0.892)
            else:
                attribute_values.append(float(items[index]))

    #REFERENCE FOR CODE TO DISPLAY GRAPH IN TEMPLATE: https://stackoverflow.com/questions/40534715/how-to-embed-matplotlib-graph-in-django-webpage
    fig, ax = plt.subplots()
    ax.plot(range(1, len(attribute_values)+1), attribute_values)
    # ax.legend(loc='upper left')
    ax.set_xlabel('Days since planting')
    ax.set_ylabel(yaxis)
    for d in range(7, len(attribute_values), 7):
        ax.axvline(x=d, color="gray", linestyle=":", linewidth=1)
    if attribute == 'RDPD':
        ax.invert_yaxis()
        ax.set_ylim(None, 0)
    if attribute == 'GSTD':
        ax.set_yticks([0, 1, 2, 3, 4, 5])
        ax.set_yticklabels(['VE', 'V3-V8', 'VT-R1', 'R2-R3', 'R4-R5', 'R6'])
    fig.suptitle(title, fontsize=16)
    imgdata = io.StringIO()
    fig.savefig(imgdata, format='svg')
    imgdata.seek(0)
    data = imgdata.getvalue()

    plt.close(fig)
    
    return data

def getFinalYield(gameOutputs):
    readingVariables = False
    finalYield = -1

    for line in gameOutputs['OOV_content']:
        items = list(filter(None, line.split(" ")))
        if items[0] == '@' and not readingVariables:
            readingVariables = True
        elif readingVariables and items[0].startswith('Yield'):
            finalYield = float(items[-2]) / 0.845                #Based on Rintu's Calibration (9/8/2025)  
            finalYield = finalYield / 62.77   
            return round(finalYield, 2)

def plotAquaSpy(date, start_day, gameInputs, gameOutputs, fertHistory, yAxis=-1):
    
    day = int(date[len(date) - 3:])

    start_day = int(start_day)

    rootArray = getRootDepth(date, gameOutputs)
    if not rootArray:
        return None

    readingSoil = False
    readingFile = False
    index = -1
    soilArray = []

    for line in gameInputs['SOL_content']:
        items = list(filter(None, line.strip("\n").split(" ")))
        if len(items) == 0 and not readingSoil:
            continue
        elif len(items) > 0 and not readingSoil:
            if (items[0] == '*UNNP230018'):
                readingFile = True
                continue
            elif (readingFile and items[0] == "@" and items[1] == "SLB"):
                index = items.index("SDUL") - 1
                index2 = items.index("SLLL") - 1
                readingSoil = True
        elif len(items) > 1 and readingSoil:
            soilArray.append({'upperLimit': float(items[index]), 'lowerLimit': float(items[index2]), "depth": int(items[0])})
            if int(items[0]) > rootArray[-1]:
                break

    readingWater = False
    index2 = -1
    waterArray = []
    ulimitArray = []
    llimitArray = []
    rootDay = 0

    for line in gameOutputs['OSW_content']:
        currentArray = []
        ulimitTempArray = []
        llimitTempArray = []
        items = list(filter(None, line.strip("\n").split(" ")))
        if len(items) == 0 and not readingWater:
            continue
        elif len(items) > 0 and not readingWater:
            if (items[0] == "@YEAR"):
                index2 = items.index("SW1D")
                readingWater = True
        elif len(items) > 1 and readingWater:
            if int(items[1]) < int(start_day):
                continue
            elif int(items[1]) >= day:
                break
            else:
                depthTracker = 0
                modifier = 2.5
                
                try:
                    for index, soilLayer in enumerate(soilArray):
                        waterLayer = float(items[index2 + index])
                        soilDepth = soilLayer['depth'] - depthTracker

                        rootDepth = rootArray[rootDay] - depthTracker

                        if rootDepth < soilDepth:
                            currentArray.append(round(waterLayer * rootDepth, 3))
                            ulimitTempArray.append(round(soilLayer['upperLimit'] * rootDepth, 3))
                            llimitTempArray.append(round(((soilLayer['upperLimit'] + soilLayer['lowerLimit'])/2) * rootDepth, 3))
                            break
                        else:
                            currentArray.append(round(waterLayer * soilDepth, 3))
                            ulimitTempArray.append(round(soilLayer["upperLimit"] * soilDepth, 3))
                            llimitTempArray.append(round(((soilLayer['upperLimit'] + soilLayer['lowerLimit'])/2) * soilDepth, 3))
                        depthTracker += soilDepth

                    rootDay += 1
                    
                    waterArray.append(round(sum(currentArray) / modifier, 3))
                    ulimitArray.append(round(sum(ulimitTempArray) / modifier, 3))
                    llimitArray.append(round(sum(llimitTempArray) / modifier, 3))
            
                except:
                    ### In case the root data terminates early ###
                    break

    limitRange = range(1, len(ulimitArray)+1)
    waterRange = range(1, len(waterArray)+1)

    alpha=0.7

    fig, ax = plt.subplots()


    # ax.plot(limitRange, ulimitArray, color="indigo")
    # ax.plot(limitRange, llimitArray, color="goldenrod")
    ax.plot(waterRange, waterArray, color="black")
    ax.legend(["Soil Water"])
    ax.fill_between(limitRange, ulimitArray, llimitArray, alpha=alpha)
    ax.set_xlabel('Days since planting')
    ax.set_ylabel("Soil Water (in)")
    ax.set_title("Root Zone Soil Water", fontsize=16)

    for d in range(7, len(waterRange), 7):
        ax.axvline(x=d, color="gray", linestyle=":", linewidth=1)

    if yAxis != -1:
        ax.set_ylim([0, yAxis])
    else:
        ax.set_ylim(bottom=0)

    ax1 = ax.twinx()
    ax1.set_ylabel("Fertilizer Applied (lbs)")
    x_values = []
    for i, fert in enumerate(fertHistory):
        if i == 0:
            x_values.append((1*7)-6)
        if i == 1:
            x_values.append((6*7)-6)
        if i == 2:
            x_values.append((9*7)-6)
        if i == 3:
            x_values.append((10*7)-6)
        if i == 4:
            x_values.append((12*7)-6)
        if i == 5:
            x_values.append((14*7)-6)
        if i == 6:
            x_values.append((15*7)-6)
    ax1.bar(x_values, fertHistory, color="sienna", width=0.1 + (0.1 * (len(waterRange)/7)))
    if len(fertHistory) == 0:
        fertHistory = [0] 
    ax1.set_ylim(0, 200)
    fig.tight_layout() 

    imgdata = io.StringIO()
    fig.savefig(imgdata, format='svg')
    imgdata.seek(0)
    data = imgdata.getvalue()

    yAxis = plt.ylim()[1]

    plt.close(fig)

    return data, yAxis

def plotWaterLayers(date, start_day, gameOutputs):
    day = int(date[len(date) - 3:])

    readingWater = False
    layerNum = 12
    waterLayers = [[] for i in range(1,layerNum)]

    for line in gameOutputs['OSW_content']:
        items = list(filter(None, line.strip("\n").split(" ")))
        if len(items) == 0 and not readingWater:
            continue
        elif len(items) > 0 and not readingWater:
            # if (items[0] == "!" and items[1].startswith("0-")):
            #     soilVolumes = [item for item in items]
            #     soilVolumes.pop(0)
            if (items[0] == "@YEAR"):
                index = items.index("SW1D")
                readingWater = True
        elif len(items) > 1 and readingWater:
            if int(items[1]) <= int(start_day):
                continue
            elif int(items[1]) > day:
                break
            else:
                for index2, layer in enumerate(waterLayers):
                    layer.append(float(items[index+index2]) + ((layerNum - index2)/10))

    desiredLayers = waterLayers[1:9]
    legendLayers = ['4"', '8"', '12"', '16"', '24"', '32"', '40"', '48"']

    fig, ax = plt.subplots()
    box = ax.get_position()
    ax.set_position([box.x0, box.y0, box.width * 0.85, box.height])
    for layer in desiredLayers:           
        ax.plot(range(1, len(layer)+1, 1), layer)
        
    for d in range(7, len(desiredLayers[0]), 7):
        ax.axvline(x=d, color="gray", linestyle=":", linewidth=1)
    ax.set_xlabel('Days since planting')
    ax.set_ylabel("Soil Water Layer")
    ax.set_yticks([])
    ax.legend(legendLayers, loc="upper right", bbox_to_anchor = (1.25, 1))
    # plt.yticks(range(1, layerNum+1), soilVolumes)
    ax.set_title("Soil Water By Depth", fontsize=16)
    imgdata = io.StringIO()
    fig.savefig(imgdata, format='svg')
    imgdata.seek(0)
    data = imgdata.getvalue()
    plt.close(fig)

    return data

def getRootDepth(date, gameOutputs):
    day = int(date[len(date) - 3:])
    reading = False
    rootArray = []

    for line in gameOutputs['OPG_content']:
        items = list(filter(None, line.split(" ")))
        if len(items) <= 33:
            continue 
        elif not reading and items[0] == "@YEAR":
            reading = True
        elif reading:
            rootArray.append(mmToInches(float(items[33]) * 1000))
            if int(items[1]) == day:
                return rootArray
        
    return rootArray

def getHistory(date, start_day, gameInputs, gameOutputs, weeklyFertilizer):
    day = int(date[len(date) - 3:])

    history = {"rain": [0.0], "et": [0.0], "irr": [0.0], "fert": [0.0], "nitrates": [0.0], "Nleach": [0.0]}
    recentHistory = {"rain": [0.0], "et": [0.0], "irr": [0.0], "fert": [0.0], "nitrates": [0.0], "Nleach": [0.0]}

    for line in gameInputs['WTH_content']:
        items = line.split(" ")
        items = [x for x in items if x]

        if len(items) == 0 or not items[0].isdigit():
            continue

        currDay = int(items[0][len(items[0]) - 3:])
        if currDay < start_day:
            continue
        elif currDay >= day:
            break
        else:
            rain = mmToInches(float(items[4]))
            history['rain'].append(rain)
            if currDay >= day - 6:
                recentHistory['rain'].append(rain)
    
    onIrrigation = False
    onFertilizer = False

    fertCount = 0
    # weeklyFertilizer = [fertilizer for fertilizer in weeklyFertilizer if fertilizer > 0]
    for line in gameInputs['MZX_content']:
        items = line.split(" ")
        items = [x for x in items if x]
        if (len(items) < 1):
            if (onFertilizer):
                break
            else:
                onFertilizer = False
                onIrrigation = False
                continue

        elif (len(items) >= 4 and items[3] == "IRVAL"):
            onIrrigation = True
            onFertilizer = False

        elif (onIrrigation):
            if (int(items[1]) < int(date)):
                irrigation = mmToInches(float(items[3]))
                history['irr'].append(irrigation)
                if (int(items[1]) >= int(date) - 7):
                    recentHistory['irr'].append(irrigation)
            
        elif (len(items) >= 6 and items[5] == "FAMN"):
            onIrrigation = False
            onFertilizer = True
        elif (onFertilizer):
            if (int(items[1]) < int(date)):
                if float(items[-1]) == 0:
                    continue
                elif float(items[-1]) == 1:
                    history['nitrates'].append(float(items[5]))
                    if (int(items[1]) >= int(date) - 7):
                        recentHistory['nitrates'].append(float(items[5]))
                else:
                    if len(weeklyFertilizer) <= fertCount:
                        break
                    fertilizer = weeklyFertilizer[fertCount]
                    fertCount += 1
                    history['fert'].append(fertilizer)
                    if (int(items[1]) >= int(date) - 7):
                        recentHistory['fert'].append(fertilizer)

    for line in gameOutputs['OEB_content']:
        items = line.split(" ")
        items = [x for x in items if x]

        if len(items) == 0 or not items[0].isdigit():
            continue
        
        currDay = int(items[1][len(items[1]) - 3:])
        if currDay < start_day:
            continue
        elif currDay >= day:
            break
        else:
            history['et'].append(mmToInches(float(items[10])))
            if currDay >= day - 6:
                recentHistory['et'].append(mmToInches(float(items[10])))

    for line in gameOutputs['NiBal_content']:
        items = list(filter(None, line.strip("\n").split(" ")))
        if len(items) == 0 or not items[0].isdigit():
            continue
        
        currDay = int(items[1])
        
        if currDay < start_day:
            continue
        elif currDay >= day or len(items) < 14:
            break
        else:
            history['Nleach'].append(float(items[13])*0.892)
            if currDay >= day - 6:
                recentHistory['Nleach'].append(float(items[13])*0.892)

        
    
    return {"history": history, "recentHistory": recentHistory}


def getNitrogenUptake(date, gameOutputs):
    day = int(date[len(date) - 3:])
    reading = False
    nitrogenUptake = 0
    totalNitrogenUptake = nitrogenUptake

    for line in gameOutputs['NiBal_content']:
        items = list(filter(None, line.split(" ")))
        if len(items) <= 5:
            continue 
        elif not reading and items[0] == "@YEAR":
            itemIndex = items.index('RNUP')
            reading = True
        elif reading:
            if not items[1].isnumeric():
                break
            nitrogenUptake = (float(items[itemIndex]))
            totalNitrogenUptake += nitrogenUptake
            if int(items[1]) == day:
                return totalNitrogenUptake
        
    return totalNitrogenUptake

def computeDSSAT(hybrid, gameInputs, gamePath): 

    if hybrid == None:
        hybrid = "IB2074 Channel213-19VTPRI"
    
    uploadInputs(gameInputs, gamePath) 
    zip_buffer = io.BytesIO()

    subHybrid = list(filter(None, hybrid.split(" ")))[0]
    commandString = "../../DSCSM048 %s A %s" % (subHybrid, gameInputs['MZX_name'])

    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
        zip_file.writestr(gameInputs['MZX_name'], "\n".join(gameInputs['MZX_content']))
        zip_file.writestr(gameInputs['SOL_name'], "\n".join(gameInputs['SOL_content']))
        zip_file.writestr(gameInputs['WTH_name'], "\n".join(gameInputs['WTH_content']))
        zip_file.writestr('command.ps1', commandString)

    zip_buffer.seek(0)     

    # Upload to S3
    s3.delete_object(Bucket = 'outputvtapsbucket', Key = f"{gamePath}.zip")
    s3.upload_fileobj(zip_buffer, 'vtapsbucket', f"{gamePath}.zip")

def checkOutputs(gamePath):

    timeout = time.time() + (60*15)
    delay = 1.0

    while time.time() < timeout:
        if checkBucket(gamePath):
            return True    
        time.sleep(delay)
        delay = min(delay * 1.1, 10.0)
    
    return False

def checkBucket(gamePath):

    key = f'{gamePath}.zip'

    try:
        s3.head_object(Bucket='outputvtapsbucket', Key=key)
        return True   
    except ClientError as e:
        code = e.response.get("Error", {}).get("Code", "")

        # if environment == "prod":
        #     logger.info(f"checkBucket error code={code} key={key} err={e}")
        # else:
        #     print("checkBucket error:", code, e)
        
        if code in ("404", "NoSuchKey", "NotFound"):
            return False

        if code in ("SlowDown", "RequestTimeout", "Throttling", "503"):
            time.sleep(0.2 + random.random() * 0.8)
            return False
        return False

def uploadInputs(gameInputs, gamePath):

    filename = FILENAME
    zip_buffer = io.BytesIO()

    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
        if 'MZX_name' not in gameInputs:
            with open(f'mzx_files/cleaned/{filename}', 'r') as f:
                contents = f.read()
                zip_file.writestr(filename, contents)
        else:
            zip_file.writestr(gameInputs['MZX_name'], "\n".join(gameInputs['MZX_content']))
        
        if 'SOL_name' not in gameInputs:
            with open("NE.SOL", 'r') as f:
                contents = f.read()
                zip_file.writestr("NE.SOL", contents)
        else:
            zip_file.writestr(gameInputs['SOL_name'], "\n".join(gameInputs['SOL_content']))

        zip_file.writestr(gameInputs["WTH_name"], "\n".join(gameInputs["WTH_content"]))
        zip_file.writestr("forecast.txt", "\n".join(gameInputs["forecast_content"]))

    zip_buffer.seek(0)

    # Upload to S3
    s3.upload_fileobj(zip_buffer, 'vtapsgamedata', f"{gamePath}.zip")


def downloadInputs(gamePath):
    zip_buffer = io.BytesIO()
    s3.download_fileobj('vtapsgamedata', f"{gamePath}.zip", zip_buffer)
    zip_buffer.seek(0)
    data = {}
    with zipfile.ZipFile(zip_buffer) as zipFile:
        for name in zipFile.namelist():
            if name[-4:] == '.MZX':
                data['MZX_name'] = name
                data['MZX_content'] = zipFile.read(name).decode('utf-8').split("\n")
            elif name[-4:] == '.SOL':
                data['SOL_name'] = name
                data['SOL_content'] = zipFile.read(name).decode('utf-8').split("\n")
            elif name[-4:] == '.WTH':
                data['WTH_name'] = name
                data['WTH_content'] = zipFile.read(name).decode('utf-8').split("\n")
            elif name == 'forecast.txt':
                data['forecast_content'] = zipFile.read(name).decode('utf-8').split("\n")

    return data

def downloadOutputs(gamePath):

    outputStatus = checkOutputs(gamePath)
    if outputStatus is False:
        return False
    
    try:
        zip_buffer = io.BytesIO()
        s3.download_fileobj('outputvtapsbucket', f"{gamePath}.zip", zip_buffer)
        zip_buffer.seek(0) 
        data = {}
        with zipfile.ZipFile(zip_buffer) as zipFile:
            for name in zipFile.namelist():
                content = zipFile.read(name).decode('utf-8').split("\n")
                name = name.split("\\")[1]
                # with open(f'exampleOutput/{name}', 'w') as f:
                #     f.write("\n".join(content))

                if name[-4:] == '.OPG':
                    data['OPG_name'] = name
                    data['OPG_content'] = content
                elif name[-4:] == '.OOV':
                    data['OOV_name'] = name
                    data['OOV_content'] = content
                elif name[-4:] == '.OSW':
                    data['OSW_name'] = name
                    data['OSW_content'] = content
                elif name[-4:] == '.OEB':
                    data['OEB_name'] = name
                    data['OEB_content'] = content
                elif name[-4:] == '.OPN':
                    data['OPN_name'] = name
                    data['OPN_content'] = content
                elif name[-4:] == '.OME':
                    data['OME_name'] = name
                    data['OME_content'] = content
                elif name == 'SoilNiBal.OUT':
                    data['NiBal_name'] = name
                    data['NiBal_content'] = content
                # elif name[-4:] == '.INP':
                #     index = 0
                #     for line in content:
                #         index += 1
                #         print(index, " INP LINE:", line)
                # elif name == 'WARNING.OUT':
                #     for line in content:
                #         if environment == 'prod':
                #             logger.info(line)
                #         print(line)

        return data
    except:
        return False
    
def createCSV(irr_total, fert_total, final_yield, final_bushel_cost, nue, nleaching, yieldVsET, gameProfile, et_history):
    buf = io.StringIO(newline='')
    writer = csv.writer(buf)
    writer.writerow(["Irrigation Total (in)", "Fertilizer Total (lbs)", "Final Yield (bu/ac)", "$ Cost/bu", "Nitrogen Use Efficiency (lbs. N/bu)", "N Leaching (lbs/ac)", "Yield vs ET (bu/in)"])
    writer.writerow([round(irr_total, 1), round(fert_total, 1), round(final_yield, 1), round(final_bushel_cost, 2), round(nue, 1), round(nleaching, 1), round(yieldVsET, 1)])

    initWeek = gameProfile.game.initWeek
    fertigationIndex = 0
    irrigationIndex = 0
    writer.writerow([])
    writer.writerow(['Week', 'Nitrogen Sufficiency Index', "Fertilizer (lbs)", "Monday Irrigation (in)", "Thursday Irrigation (in)", "Fertigation Irrigation (in)", "ET (in)"])
    for index, nsi in enumerate(gameProfile.nitrogen_sufficiency_array):
        index += initWeek
        et = et_history[index]
        fertigation = 0
        if len(gameProfile.monday_irrigation) > irrigationIndex:
            monday_irrigation = gameProfile.monday_irrigation[irrigationIndex]
            thursday_irrigation = gameProfile.thursday_irrigation[irrigationIndex]
        else:
            monday_irrigation = 0
            thursday_irrigation = 0
        irrigationIndex += 1
        if index == 1 and len(gameProfile.weekly_fertilizer) > 0:
            fertilizer = gameProfile.weekly_fertilizer[0]
        elif index == 6 and len(gameProfile.weekly_fertilizer) > 1:
            fertilizer = gameProfile.weekly_fertilizer[1]
        elif index == 9 and len(gameProfile.weekly_fertilizer) > 2:
            fertilizer = gameProfile.weekly_fertilizer[2]
            fertigation = gameProfile.fertigation[fertigationIndex]
            fertigationIndex += 1
        elif index == 10 and len(gameProfile.weekly_fertilizer) > 3:
            fertilizer = gameProfile.weekly_fertilizer[3]
            fertigation = gameProfile.fertigation[fertigationIndex]
            fertigationIndex += 1
        elif index == 12 and len(gameProfile.weekly_fertilizer) > 4:
            fertilizer = gameProfile.weekly_fertilizer[4]
            fertigation = gameProfile.fertigation[fertigationIndex]
            fertigationIndex += 1
        elif index == 14 and len(gameProfile.weekly_fertilizer) > 5:
            fertilizer = gameProfile.weekly_fertilizer[5]
            fertigation = gameProfile.fertigation[fertigationIndex]
            fertigationIndex += 1
        elif index == 15 and len(gameProfile.weekly_fertilizer) > 6:
            fertilizer = gameProfile.weekly_fertilizer[6]
            fertigation = gameProfile.fertigation[fertigationIndex]
            fertigationIndex += 1
        else:
            fertilizer = "-"
            fertigation = "-"
                
        monday_irrigation = 0 if monday_irrigation == None else monday_irrigation
        thursday_irrigation = 0 if thursday_irrigation == None else thursday_irrigation
        fertilizer = 0 if fertilizer == None else fertilizer
        writer.writerow([index, round(nsi, 1), fertilizer, round(monday_irrigation, 1), round(thursday_irrigation, 1), fertigation, et])

    return buf.getvalue().encode("utf-8-sig")

def getRainiest():
    weatherFiles = os.listdir("weather_files")
    finalName = ""
    finalSum = 99999
    for file in weatherFiles:
        fullPath = os.path.join("weather_files", file)
        with open(fullPath, 'r') as file:
            content = file.read().split("\n")
            tempSum = 0

            for line in content:
                items = list(filter(None, line.split(" ")))
                if len(items) > 5 and items[0].isnumeric():
                    tempSum += float(items[4])

            if tempSum < finalSum:
                finalSum = tempSum
                finalName = fullPath
    print("UNRANIEST NAME:", finalName)

def setHybrid(content, hybrid):
    isCultivar = False
    newContent = []
    for line in content:
        items =  list(filter(None, line.split(" ")))
        if isCultivar:
            newLine = f" 1 MZ {hybrid}"
            newContent.append(newLine)
            isCultivar = False
        else:
            newContent.append(line)

        if len(items) == 4 and items[2] == 'INGENO':
            isCultivar = True

    return newContent

def getSeedCost(hybrid, seeding_rate):
    seedCosts = {'IB2074 Channel213-19VTPRIB': 3.38, 'IB2075 Fontanelle 11D637': 3.28, 'IB2073 Pioneer 0801AM': 2.81, 'IB2072 Pioneer 1197AM': 2.94, 'IB1071 Pioneer 1366AML': 3.04, 'IB1073 Pioneer 1185': 3.25}
    return (seedCosts[hybrid]) * (seeding_rate/1000)

def getGDU(date, gameOutputs):
    reading = False
    day = int(date[len(date) - 3:])

    leaves = 0
    maxLeaves = 0

    stage = 0
    tempStage = 0

    gwad = 0
    maxGWAD = 0
    for line in gameOutputs['OPG_content']:
        items = list(filter(None, line.split(" ")))
        if len(items) <= 1:
            if reading:
                break
            else:
                continue
        
        if reading == False and items[0] == '@YEAR':
            reading = True
            continue
        
        
        if reading == True:
            doy = items[1]
            leafNum = float(items[4])
            gwadNum = int(items[9])

            if str(day) == str(doy):
                leaves = leafNum
                gwad = gwadNum

            if leafNum > maxLeaves:
                maxLeaves = leafNum


            if gwadNum > maxGWAD:
                maxGWAD = gwadNum

    reading = False
    reading2 = False
    for line in gameOutputs['OME_content']:
        items = list(filter(None, line.split(" ")))
        if len(items) < 1:
            continue
        elif reading2 and len(items) < 9:
            break

        if reading == False and items[0] == '@RUN':
            reading = True
            continue
        elif reading == True and reading2 == False:
            reading2 = True
            continue

        if reading2 == True:
            doy = items[4]
            stageNum = items[8]

            if int(doy) > (int(day) + 7):
                break

            if int(doy) <= int(day):
                if stageNum == '09':
                    tempStage = 'VE'
                elif stageNum == '03':
                    stage = "R1"
                elif stageNum == '04':
                    stage = 'R2'
                elif stageNum == '05':
                    stage = 'R6'
            elif int(doy) > int(day):
                if stageNum == '09':
                    return 'VE'
    
    if maxGWAD > 0:
        gwadRatio = gwad/maxGWAD
    else:
        gwadRatio = 0

    if stage != 0:
        if stage == 'R6':
            return stage
        elif gwadRatio >= 0.25:
            if gwadRatio >= 0.75:
                return "R5"
            elif gwadRatio >= 0.5:
                return "R4"
            else:
                return "R3"
        else:
            return stage
    elif leaves >= maxLeaves:
        return 'VT'
    elif leaves < maxLeaves:
        if leaves < 2:
            if tempStage == 0:
                return 'Planting'
            else:
                return tempStage
        else:
            return f'V{int(leaves)}'
        
def createSimulatedGame(date, game, gamePath, gameInputs):
        simulatedGamePath = gamePath + "_simulated"
        if checkBucket(simulatedGamePath) is False:    
            gameInputsSimulated = copy.deepcopy(gameInputs)
            for weekNum in range(21):
                fertQuantity = 0
                if weekNum == 0 or weekNum == 5:
                    fertQuantity = 75
                elif weekNum == 8 or weekNum == 9 or weekNum == 11 or weekNum == 13 or weekNum == 14:
                    fertQuantity = 30


                gameInputsSimulated['MZX_content'] = addIrrigation(gameInputsSimulated['MZX_content'], [1, 1], fertQuantity, int(date) + (7 * (weekNum)), weekNum)
                gameInputsSimulated['MZX_content'] = addFertilizer(gameInputsSimulated['MZX_content'], fertQuantity, [1, 1], int(date) + (7 * (weekNum)), game.game.waterNitrates)

#             computeDSSAT(game.hybrid, gameInputsSimulated, simulatedGamePath)

# def getDSSATFiles():
#     import copy

#     gamePath = 'id-4'

#     MZX_content = ""
#     with open(f'mzx_files/cleaned/{FILENAME}', 'r') as f:
#         MZX_content = f.read().split("\n")

#     with open("NE.SOL", 'r') as f:
#         SOL_content = f.read()

#     # irrigationAmounts = [0, 0.05, 0.10, 0.15, 0.20, 0.25]
#     irrigationAmounts = [0.75]
#     fertilizerAmounts = range(0, 310, 10)
#     hybrids = ['IB2074 Channel213-19VTPRIB', 'IB2075 Fontanelle 11D637', 'IB2073 Pioneer 0801AM']
#     weatherFiles = ['NEME2001.WTH', 'NEME2401.WTH', 'NEME2501.WTH']
#     # weatherFiles = ['NEME2001.WTH', 'NEME1001.WTH', 'NEME1901.WTH']

#     # 2025 - Hot & Rainy
#     # 2011 - Mild & Rainy
#     # 2019 - Cold & Rainy
#     # 2024 - Hot & Normal
#     # 2010 - Mild & Normal
#     # 2009 - Cold & Normal
#     # 2020 - Hot & Dry
#     # 2022 - Mild & Dry
#     # N/A  - Cold & Dry

#     fertilizerWeeks = [1, 6, 9, 10, 12, 14, 15]
#     fertilizerProfile = [0.3, 0.3, 0.08, 0.08, 0.08, 0.08, 0.08]

#     start_date = getDate(MZX_content)
#     start_day = int(start_date) % 1000
#     MZX_content = setSeedingRate(MZX_content, 32000)

#     rows = []    

#     for weatherFile in weatherFiles:
#         print("WEATHER ITER:", weatherFile)
#         file = open(f"weather_files/{weatherFile}")
#         fileContents = file.read().split("\n")
#         weather_content = changeWeatherYear(fileContents, 2020)
#         forecast_content = forecastWeather(weather_content).split("\n")

#         for irrAmount in irrigationAmounts:
#             print("IRRIGATION ITER:", irrAmount)
#             irr_content = copy.deepcopy(MZX_content)
#             for week in range(21):
#                 date = int(start_date) + (week*7)
#                 irr_content = addIrrigation(irr_content, [irrAmount, irrAmount], 0, date, week)

#             for fertAmount in fertilizerAmounts:
#                 print("FERTILIZER ITER:", fertAmount)
#                 fert_content = copy.deepcopy(irr_content)
#                 for index, week in enumerate(fertilizerWeeks):
#                     fertilizerQuantity = str(round(fertAmount * fertilizerProfile[index], 2))
#                     date = int(start_date) + ((week-1)*7)
#                     fert_content = addFertilizer(fert_content, fertilizerQuantity, [0, 0], date, 0)

#                 for hybrid in hybrids:
#                     print("HYBRID ITER:", hybrid)
#                     hybrid_content = copy.deepcopy(fert_content)
#                     hybrid_content = setHybrid(hybrid_content, hybrid)

#                     gameInputs = {'MZX_name': FILENAME, 
#                                     'MZX_content': hybrid_content, 
#                                     'SOL_name': 'NE.SOL', 
#                                     'SOL_content': SOL_content,
#                                     'WTH_name': "NEME2001.WTH",
#                                     'WTH_content': weather_content,
#                                     'forecast_content': forecast_content}

#                     computeDSSAT(hybrid, gameInputs, gamePath)

#                     time.sleep(10)

#                     gameOutputs = downloadOutputs(gamePath)

#                     try:

#                         finalYield = getFinalYield(gameOutputs)

#                     except:
#                         print("ERROR")
#                         continue

#                     leached = getNitrogenLeaching(str(int(start_date)+(7*21)), start_day, gameOutputs)

#                     rows.append({"Yield": finalYield, "N Leached": leached, "Weather File": weatherFile, "Hybrid": hybrid, "Irrigation Amount": irrAmount, "Fertilizer Amount": fertAmount, "Fertilizer Proportions": fertilizerProfile})

#     df = pd.DataFrame(rows)
#     df.to_csv("yieldOutputs.csv", index=False)